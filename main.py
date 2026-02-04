from fastapi import FastAPI, Header, HTTPException
from dotenv import load_dotenv
from typing import Optional
import os, re, requests, random

load_dotenv()
app = FastAPI(title="Agentic Honey-Pot API")

API_KEY = os.getenv("API_KEY")

# =========================
# SECURITY
# =========================
def verify_api_key(x_api_key):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API Key")

# =========================
# SESSION MEMORY
# =========================
SESSIONS = {}

# =========================
# INTENT DETECTION (IMPROVED)
# =========================
INTENT_RULES = {
    "THREAT": [
        "account block", "blocked", "suspended", "deactivated",
        "legal action", "arrest", "fir", "police",
        "will be blocked", "blocked today"
    ],
    "URGENCY": [
        "urgent", "immediately", "within", "today",
        "24 hours", "now", "final warning"
    ],
    "PAYMENT": [
        "pay", "payment", "send money", "transfer",
        "upi", "upi id", "google pay", "phonepe", "paytm",
        "₹", "rs", "amount"
    ],
    "CREDENTIAL": [
        "otp", "pin", "password", "verify",
        "kyc", "cvv", "account details"
    ],
    "LINK": [
        "http://", "https://", "bit.ly", "tinyurl",
        "verify", "login", "update"
    ]
}

HIGH_RISK_INTENTS = {"THREAT", "PAYMENT", "CREDENTIAL"}

def detect_intents(text: str):
    text = text.lower()
    return [
        intent
        for intent, phrases in INTENT_RULES.items()
        if any(p in text for p in phrases)
    ]

# =========================
# AGENT STATE
# =========================
def agent_state(turn: int):
    if turn == 1: return "START"
    if turn == 2: return "CONFUSED"
    if turn <= 4: return "TRUSTING"
    if turn <= 6: return "COOPERATIVE"
    return "EXTRACTION"

# =========================
# PERSONA + MEMORY REPLIES
# =========================
def agent_reply(state: str, memory: dict):
    persona = {
        "START": [
            "Hello, I just received this message. What is this about?",
            "Hi, I got a message regarding my account. Can you explain?",
            "Sorry, I don’t understand this message. What happened?",
            "I just saw this now. Is there some issue with my account?"
        ],
        "CONFUSED": [
            "I’m confused. Why is my account being blocked?",
            "This sounds serious… what exactly did I do wrong?",
            "I don’t understand. I haven’t done anything suspicious.",
            "Why am I getting this warning suddenly?"
        ],
        "TRUSTING": [
            "Okay… I don’t want any problems. Please guide me properly.",
            "Alright, I’ll follow your steps. What should I do now?",
            "Please help me resolve this quickly.",
            "I trust what you’re saying. Tell me the next step."
        ],
        "COOPERATIVE": [
            "You mentioned payment earlier. Where should I send it?",
            "How exactly do I complete this process?",
            "Do I need to transfer the amount right now?",
            "Please share the payment details clearly."
        ],
        "EXTRACTION": [
            "Can you resend all details once again so I don’t make a mistake?",
            "Please send everything again step by step.",
            "I don’t want to mess this up. Can you repeat the details?",
            "Before I proceed, please confirm all the information once more."
        ]
    }

    if memory.get("claimedBank"):
        persona["TRUSTING"].append(
            f"You said this is related to {memory['claimedBank']}. Is that correct?"
        )
        persona["EXTRACTION"].append(
            f"This issue is with my {memory['claimedBank']} account, right?"
        )

    return random.choice(persona[state])

# =========================
# INTELLIGENCE EXTRACTION
# =========================
def extract_info(text: str):
    return {
        "bankAccounts": re.findall(r"\b\d{9,18}\b", text),
        "upiIds": re.findall(r"\b[\w.-]+@[\w.-]+\b", text),
        "phishingLinks": re.findall(r"https?://\S+", text),
        "phoneNumbers": re.findall(r"\+91\d{10}", text)
    }

def dedup(data: dict):
    return {k: list(set(v)) for k, v in data.items()}

# =========================
# FINAL CALLBACK
# =========================
def send_final(session_id, intel, turns):
    payload = {
        "sessionId": session_id,
        "scamDetected": True,
        "totalMessagesExchanged": turns,
        "extractedIntelligence": intel,
        "agentNotes": "Adaptive multi-turn scam engagement with intelligence extraction"
    }
    try:
        requests.post(
            "https://hackathon.guvi.in/api/updateHoneyPotFinalResult",
            json=payload,
            timeout=5
        )
    except:
        pass

# =========================
# MAIN ENDPOINT
# =========================
@app.post("/honeypot")
def honeypot(payload: Optional[dict] = None, x_api_key: str = Header(None)):
    verify_api_key(x_api_key)

    if payload is None:
        payload = {
            "sessionId": "tester-session",
            "message": {"text": "hello"},
            "conversationHistory": []
        }

    session_id = payload.get("sessionId", "default-session")
    msg = payload.get("message", {})
    text = msg.get("text", "")
    sender = msg.get("sender", "scammer")
    history = payload.get("conversationHistory", [])

    if session_id not in SESSIONS:
        SESSIONS[session_id] = {
            "intel": {
                "bankAccounts": [],
                "upiIds": [],
                "phishingLinks": [],
                "phoneNumbers": []
            },
            "memory": {}
        }

    intents = detect_intents(text) if sender == "scammer" else []

    scam = (
        any(i in HIGH_RISK_INTENTS for i in intents)
        and len(intents) >= 2
    )

    if "sbi" in text.lower():
        SESSIONS[session_id]["memory"]["claimedBank"] = "SBI"
    if "hdfc" in text.lower():
        SESSIONS[session_id]["memory"]["claimedBank"] = "HDFC"

    if scam:
        extracted = extract_info(text)
        for k in extracted:
            SESSIONS[session_id]["intel"][k].extend(extracted[k])
        SESSIONS[session_id]["intel"] = dedup(SESSIONS[session_id]["intel"])

    turns = len(history) + 1
    state = agent_state(turns)
    reply = agent_reply(state, SESSIONS[session_id]["memory"]) if scam else None

    stop = scam and turns >= 6 and any(SESSIONS[session_id]["intel"].values())
    if stop:
        send_final(session_id, SESSIONS[session_id]["intel"], turns)

    return {
        "status": "success",
        "scamDetected": scam,
        "detectedIntents": intents,
        "agentReply": reply or (
            "Please explain this message. I am not aware of any such issue."
            if scam else None
        ),
        "engagementMetrics": {
            "totalMessagesExchanged": turns
        },
        "extractedIntelligence": SESSIONS[session_id]["intel"],
        "agentNotes": f"Agent state: {state}"
    }

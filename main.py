from fastapi import FastAPI, Header, HTTPException
from dotenv import load_dotenv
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
# INTENT DETECTION (PHRASES)
# =========================
INTENT_RULES = {
    "THREAT": ["account blocked", "account suspended", "legal action", "arrest"],
    "PAYMENT": ["send money", "transfer", "pay immediately", "upi transfer"],
    "CREDENTIAL": ["share otp", "send otp", "verify account"],
    "LINK": ["click this link", "open the link"]
}

def detect_intents(text):
    text = text.lower()
    return [i for i, phrases in INTENT_RULES.items() if any(p in text for p in phrases)]

# =========================
# AGENT STATE
# =========================
def agent_state(turn):
    if turn <= 1: return "START"
    if turn <= 3: return "CONFUSED"
    if turn <= 5: return "TRUSTING"
    if turn <= 7: return "COOPERATIVE"
    return "EXTRACTION"

# =========================
# PERSONA + MEMORY REPLIES
# =========================
def agent_reply(state, memory):
    persona = {
        "START": [
            "Hello, I just received this message. What is this about?",
            "Hi, I’m not sure why I got this. Can you explain?"
        ],
        "CONFUSED": [
            "I’m really confused. Why is my account being blocked?",
            "This sounds serious… what exactly happened?"
        ],
        "TRUSTING": [
            "Okay… I don’t want problems. Please guide me properly.",
            "Alright, I’ll follow your steps."
        ],
        "COOPERATIVE": [
            "You mentioned payment earlier. Where should I send it?",
            "How exactly do I complete this process?"
        ],
        "EXTRACTION": [
            "You said this is urgent. Can you send all details again?",
            "Please resend everything once more so I don’t mess up."
        ]
    }

    # 🧠 Memory injection
    if memory.get("claimedBank"):
        persona["EXTRACTION"].append(
            f"You said this is related to {memory['claimedBank']}. Can you confirm again?"
        )

    return random.choice(persona[state])

# =========================
# INTELLIGENCE EXTRACTION
# =========================
def extract_info(text):
    return {
        "bankAccounts": re.findall(r"\b\d{9,18}\b", text),
        "upiIds": re.findall(r"\b[\w.-]+@[\w.-]+\b", text),
        "phishingLinks": re.findall(r"https?://\S+", text),
        "phoneNumbers": re.findall(r"\+91\d{10}", text)
    }

def dedup(d): return {k: list(set(v)) for k,v in d.items()}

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
    except: pass

# =========================
# MAIN ENDPOINT
# =========================
@app.post("/honeypot")
def honeypot(payload: dict, x_api_key: str = Header(None)):
    verify_api_key(x_api_key)

    session_id = payload["sessionId"]
    msg = payload["message"]
    text = msg["text"]
    sender = msg.get("sender", "scammer")
    history = payload.get("conversationHistory", [])

    if session_id not in SESSIONS:
        SESSIONS[session_id] = {
            "intel": {"bankAccounts": [], "upiIds": [], "phishingLinks": [], "phoneNumbers": []},
            "memory": {}
        }

    intents = detect_intents(text) if sender == "scammer" else []
    scam = bool(intents)

    # 🧠 Memory capture
    if "sbi" in text.lower(): SESSIONS[session_id]["memory"]["claimedBank"] = "SBI"
    if "hdfc" in text.lower(): SESSIONS[session_id]["memory"]["claimedBank"] = "HDFC"

    if scam:
        extracted = extract_info(text)
        for k in extracted:
            SESSIONS[session_id]["intel"][k].extend(extracted[k])
        SESSIONS[session_id]["intel"] = dedup(SESSIONS[session_id]["intel"])

    turns = len(history) + 1
    state = agent_state(turns)
    reply = agent_reply(state, SESSIONS[session_id]["memory"]) if scam else None

    stop = scam and turns >= 7 and any(SESSIONS[session_id]["intel"].values())
    if stop:
        send_final(session_id, SESSIONS[session_id]["intel"], turns)

    return {
        "status": "success",
        "scamDetected": scam,
        "detectedIntents": intents,
        "agentReply": reply,
        "engagementMetrics": {"totalMessagesExchanged": turns},
        "extractedIntelligence": SESSIONS[session_id]["intel"],
        "agentNotes": f"Agent state: {state}"
    }

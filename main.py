from fastapi import FastAPI, Header, HTTPException
from dotenv import load_dotenv
import os
import re
import requests

load_dotenv()

app = FastAPI(title="Agentic Honey-Pot API")

API_KEY = os.getenv("API_KEY")

# =========================
# API KEY CHECK
# =========================
def verify_api_key(x_api_key: str):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API Key")

# =========================
# IN-MEMORY SESSION STORE
# =========================
SESSIONS = {}

# =========================
# INTENT DETECTION (SEMANTIC RULES)
# =========================
INTENT_RULES = {
    "THREAT": ["blocked", "suspended", "legal", "arrest"],
    "PAYMENT_REQUEST": ["pay", "transfer", "send", "upi"],
    "LINK_REDIRECTION": ["http", "click", "link"],
    "CREDENTIAL_REQUEST": ["otp", "password", "verify"]
}

def detect_intents(text: str):
    text = text.lower()
    intents = []
    for intent, keywords in INTENT_RULES.items():
        if any(k in text for k in keywords):
            intents.append(intent)
    return list(set(intents))

# =========================
# AGENT STATE MACHINE
# =========================
def get_agent_state(history_len: int):
    if history_len <= 1:
        return "START"
    elif history_len <= 3:
        return "CONFUSED"
    elif history_len <= 5:
        return "TRUSTING"
    elif history_len <= 7:
        return "COOPERATIVE"
    else:
        return "EXTRACTION"

# =========================
# AGENT REPLIES
# =========================
def agent_reply(state: str):
    responses = {
        "START": "Hello, I just received this message. What happened?",
        "CONFUSED": "I’m confused 😟 why is my account blocked?",
        "TRUSTING": "Okay… I don’t want any issues. Please guide me.",
        "COOPERATIVE": "You mentioned payment. Where exactly should I send it?",
        "EXTRACTION": "Can you resend all details once again so I don’t make a mistake?"
    }
    return responses.get(state, "Please explain clearly.")

# =========================
# INTELLIGENCE EXTRACTION
# =========================
def extract_intelligence(text: str, intents: list):
    return {
        "bankAccounts": re.findall(r"\b\d{9,18}\b", text),
        "upiIds": re.findall(r"\b[\w.-]+@[\w.-]+\b", text),
        "phishingLinks": re.findall(r"https?://\S+", text),
        "phoneNumbers": re.findall(r"\+91\d{10}", text),
        "suspiciousKeywords": [i.lower() for i in intents]
    }

def deduplicate_intelligence(data: dict):
    return {k: list(set(v)) for k, v in data.items()}

# =========================
# FINAL CALLBACK (MANDATORY)
# =========================
def send_final_callback(session_id, intelligence, total_msgs):
    payload = {
        "sessionId": session_id,
        "scamDetected": True,
        "totalMessagesExchanged": total_msgs,
        "extractedIntelligence": intelligence,
        "agentNotes": "Threat-based payment redirection scam detected"
    }

    try:
        requests.post(
            "https://hackathon.guvi.in/api/updateHoneyPotFinalResult",
            json=payload,
            timeout=5
        )
    except Exception:
        pass

# =========================
# MAIN API ENDPOINT (⚠️ PATH FIXED)
# =========================
@app.post("/honeypot")
def honeypot(payload: dict, x_api_key: str = Header(None)):
    verify_api_key(x_api_key)

    session_id = payload.get("sessionId", "default-session")
    message_text = payload["message"]["text"]
    history = payload.get("conversationHistory", [])

    # Init session memory
    if session_id not in SESSIONS:
        SESSIONS[session_id] = {
            "intelligence": {
                "bankAccounts": [],
                "upiIds": [],
                "phishingLinks": [],
                "phoneNumbers": [],
                "suspiciousKeywords": []
            }
        }

    # Detect intents
    intents = detect_intents(message_text)
    scam_detected = len(intents) > 0

    # Extract intelligence incrementally
    extracted = extract_intelligence(message_text, intents)
    for key in extracted:
        SESSIONS[session_id]["intelligence"][key].extend(extracted[key])

    # Deduplicate session intelligence
    SESSIONS[session_id]["intelligence"] = deduplicate_intelligence(
        SESSIONS[session_id]["intelligence"]
    )

    intelligence = SESSIONS[session_id]["intelligence"]

    history_len = len(history) + 1
    state = get_agent_state(history_len)

    reply = agent_reply(state) if scam_detected else "Please explain clearly."

    # STOP CONDITION → FINAL CALLBACK
    stop = (
        scam_detected and
        history_len >= 6 and
        any(len(v) > 0 for v in intelligence.values())
    )

    if stop:
        send_final_callback(session_id, intelligence, history_len)

    return {
        "status": "success",
        "scamDetected": scam_detected,
        "detectedIntents": intents,
        "agentReply": reply,
        "engagementMetrics": {
            "totalMessagesExchanged": history_len
        },
        "extractedIntelligence": intelligence,
        "agentNotes": f"Agent state: {state}"
    }

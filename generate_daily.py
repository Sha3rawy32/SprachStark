#!/usr/bin/env python3
"""
Daily auto-generator for SprachStark (German Customer Service & HR Edition).
Runs once per day via GitHub Actions and updates:
  1. passages.json        -> 5 new German CS phone calls (2x B1, 2x B2, 1x C1; 18 turns each)
  2. interview_daily.json -> 5 new German HR/CS interview MCQ cards (with Egyptian Arabic flip side)
  3. hr_daily.json        -> Fresh daily German HR voice interview scripts for all 10 accounts
Zero external dependencies required (Python stdlib only).
"""
import datetime
import json
import os
import random
import re
import sys
import time
import urllib.request

PASSAGES_FILE = "passages.json"
INTERVIEW_MCQ_FILE = "interview_daily.json"
HR_DAILY_FILE = "hr_daily.json"

MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
DAILY_PLAN = ["B1", "B1", "B2", "B2", "C1"]
TURN_COUNT = int(os.environ.get("TURN_COUNT", "18"))
DAILY_MCQ_COUNT = int(os.environ.get("DAILY_MCQ_COUNT", "5"))

ACCOUNTS = [
    ("شحن وتوصيل (DHL / Hermes)", "DHL Paket / Sendungsverfolgung", "📦"),
    ("متاجر إلكترونية وإرجاع (Amazon.de / Zalando)", "Amazon.de / Rückgabe & Garantie", "💻"),
    ("اتصالات وإنترنت (Telekom / Vodafone)", "Telekom / Internet & Störung", "📶"),
    ("بنوك وأمان وكروت (N26 / Sparkasse)", "N26 / Betrugsabteilung & Sicherheit", "🏦"),
    ("طيران وقطارات وتعويضات (Lufthansa / DB)", "Lufthansa / Umbuchung & EU261", "✈️"),
    ("طاقة وفواتير (E.ON / Vattenfall)", "E.ON / Jahresabrechnung & Abschlag", "⚡"),
    ("تأمين صحي (TK / AOK Krankenkasse)", "TK / Erstattung & DSGVO", "🏥"),
    ("قطارات وتذاكر (Deutsche Bahn)", "DB / Verspätung & Fahrgastrechte", "🚆"),
    ("فنادق وحجوزات (Booking.com DE)", "Booking.com / Stornierung & Hilfe", "🏨"),
    ("أجهزة وضمان (MediaMarkt / Saturn)", "MediaMarkt / Garantie & Reparatur", "🛋️"),
]

HR_ACCOUNTS = [
    ("amazon", "Amazon.de — Kundenservice", "e-commerce orders, missing packages, password security, de-escalation"),
    ("telekom", "Telekom — Tech & Störung", "internet outages, router checks, PUK code, DSGVO, warm transfer"),
    ("dhl", "DHL Paket — Logistik", "lost parcels, damage claims, Verlustbescheinigung, peak season pressure"),
    ("zalando", "Zalando — E-Commerce", "late refunds, wrong sizes, Sie vs Du tone, de-escalation"),
    ("booking", "Booking.com — Travel", "cancelled hotel bookings, neutral mediation, refund timelines, multitasking"),
    ("eon", "E.ON / Vattenfall — Energie", "high annual bills, fixed vs variable tariffs, Abschlag, payment plans"),
    ("tk", "TK / AOK — Krankenkasse", "medical privacy (DSGVO), delayed claims, Vollmacht, empathy vs policy"),
    ("n26", "N26 / Deutsche Bank", "phishing SMS, card blocking, PIN/TAN rules, fraud reimbursement"),
    ("lufthansa", "Lufthansa / DB — Travel", "flight cancellation, rebooking, EU261, nicht vorgreifen"),
    ("vodafone", "Vodafone — Support", "APN settings, roaming abroad, repeat callers, AHT vs quality"),
]

AGENT_NAMES = ["Lukas", "Hannah", "Jonas", "Sophie", "Stefan", "Lena", "Felix", "Marie"]
CUSTOMER_NAMES = ["Karim", "Youssef", "Mina", "Thomas", "Anouk", "Omar", "Julia", "David"]
MOODS = [
    "متضايق ومستعجل",
    "هادي بس محبط",
    "مضغوط وشغله واقف",
    "خايف على فلوسه",
    "غاضب وبيطالب بحقوقه",
    "حائر ومحتاج توضيح",
]


def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def call_gemini(api_key, prompt, timeout=180, retries=3):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.85,
            "responseMimeType": "application/json",
        },
    }
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            text = body["candidates"][0]["content"]["parts"][0]["text"].strip()
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
            # Clean trailing commas before } or ] that occasionally break json.loads
            text = re.sub(r",\s*([}\]])", r"\1", text)
            return json.loads(text)
        except Exception as exc:
            last_err = exc
            print(f"  [retry {attempt}/{retries}] {exc}", file=sys.stderr)
            if attempt < retries:
                time.sleep(2 * attempt)
    raise last_err


def generate_one_call(api_key, today_str, slot_idx, topic, account, emoji, level, agent_name, cust_name, mood, recent_titles):
    ticket_id = f"{account.split()[0][:3].upper()}-{random.randint(10000, 99999)}"
    prompt = f"""
Create ONE completely realistic, unscripted-sounding **GERMAN (de-DE) Customer Service CALL CENTER phone call** between:
- Speaker A: "Agent ({agent_name})" — professional German customer service representative (polite Sie)
- Speaker B: "Kunde ({cust_name})" — German-speaking customer calling with a real, concrete problem (mood: {mood})

Account / Industry: {account} ({topic})
CEFR Level: {level}
Date: {today_str}

Avoid repeating these recent scenarios: {json.dumps(recent_titles, ensure_ascii=False)}

STRICT RULES:
- Full **{TURN_COUNT}-turn alternating phone call** with natural call flow.
- Store the German sentence text in the field `"nl"` (UI schema key), Egyptian Arabic translation in `"eg"`, Arabic phonetic hint in `"phonetic"`, and sharp coaching note in `"note"`.
- Include **10 key German vocabulary items** with accurate article (`der`, `die`, `das`, or `""`).
- Include **5 IQ-TEST STYLE analytical comprehension questions** with:
  - `qNl`: natural GERMAN question (front of the flip card)
  - `options`: 4 concise options in GERMAN (front of the flip card)
  - `correct`: 0, 1, 2, or 3
  - `explainNl`: short explanation in GERMAN
  - `q` and `qEg`: Egyptian Arabic translation of `qNl` (back of the flip card)
  - `optionsEg`: 4 Egyptian Arabic translations of `options` (back of the flip card)
  - `explain`: clear explanation in Egyptian Arabic (back of the flip card)

Return ONLY valid JSON matching this exact schema:
{{
  "id": "de-call-{today_str}-{slot_idx}",
  "date": "{today_str}",
  "topic": "{topic}",
  "account": "{account}",
  "ticket": "{ticket_id}",
  "mood": "{mood}",
  "emoji": "{emoji}",
  "level": "{level}",
  "speakerA": "Agent ({agent_name})",
  "speakerB": "Kunde ({cust_name})",
  "titleNl": "Short realistic German call title",
  "titleEg": "Catchy Egyptian Arabic call title",
  "tip": "Practical German call center coaching tip in Egyptian Arabic",
  "sentences": [
    {{ "speaker": "A", "speakerName": "Agent ({agent_name})", "nl": "...", "eg": "...", "phonetic": "...", "note": "..." }},
    {{ "speaker": "B", "speakerName": "Kunde ({cust_name})", "nl": "...", "eg": "...", "phonetic": "...", "note": "..." }}
  ],
  "vocab": [
    {{ "word": "der/die/das Wort", "article": "der|die|das|", "eg": "Egyptian meaning", "phonetic": "Arabic phonetic", "ex": "Short German example" }}
  ],
  "quiz": [
    {{ "category": "🧠 استنتاج منطقي", "qNl": "German question", "q": "ترجمة السؤال بالمصري", "qEg": "ترجمة السؤال بالمصري", "options": ["DE 1", "DE 2", "DE 3", "DE 4"], "optionsEg": ["AR 1", "AR 2", "AR 3", "AR 4"], "correct": 0, "explainNl": "DE explanation", "explain": "AR explanation" }}
  ]
}}
Generate EXACTLY {TURN_COUNT} alternating turns, 10 vocab items, and 5 analytical quiz questions.
"""
    p = call_gemini(api_key, prompt)
    for key in ("titleNl", "titleEg", "sentences", "vocab", "quiz"):
        if key not in p:
            raise ValueError(f"Generated call JSON missing key: {key}")
    p["id"] = f"de-call-{today_str}-{slot_idx}"
    p["date"] = today_str
    p["topic"] = topic
    p["account"] = account
    p["ticket"] = ticket_id
    p["mood"] = mood
    p["emoji"] = emoji
    p["level"] = level
    p["speakerA"] = f"Agent ({agent_name})"
    p["speakerB"] = f"Kunde ({cust_name})"
    return p


def generate_daily_calls(api_key, today_str):
    passages = load_json(PASSAGES_FILE, [])
    if not isinstance(passages, list):
        passages = []
    existing_today = [p for p in passages if p.get("date") == today_str]
    if len(existing_today) >= len(DAILY_PLAN):
        print(f"[Calls] Already have {len(existing_today)} German calls for {today_str}. Skipping.")
        return

    needed_levels = DAILY_PLAN[len(existing_today):]
    chosen_accounts = random.sample(ACCOUNTS, k=len(needed_levels))
    agents = random.sample(AGENT_NAMES, k=len(needed_levels))
    custs = random.sample(CUSTOMER_NAMES, k=len(needed_levels))
    recent_titles = [p.get("titleNl", "") for p in passages[:40]]
    new_items = []

    for idx, (level, (topic, account, emoji), ag, cu) in enumerate(
        zip(needed_levels, chosen_accounts, agents, custs), start=1
    ):
        slot_idx = len(existing_today) + idx
        mood = random.choice(MOODS)
        print(f"[Calls] Generating [{slot_idx}/{len(DAILY_PLAN)}] {level} - {account}...")
        try:
            item = generate_one_call(api_key, today_str, slot_idx, topic, account, emoji, level, ag, cu, mood, recent_titles)
            new_items.append(item)
            recent_titles.append(item["titleNl"])
            passages = [item] + passages
            passages = passages[:350]
            save_json(PASSAGES_FILE, passages)
            print(f"[Calls] Saved call {slot_idx}/{len(DAILY_PLAN)} ({level} - {account})")
        except Exception as call_exc:
            print(f"[Calls] Skipped slot {slot_idx} after retries: {call_exc}", file=sys.stderr)
        if idx < len(needed_levels):
            time.sleep(2)
    print(f"[Calls] Saved {len(new_items)} new German CS calls for {today_str}.")


def generate_daily_hr_mcqs(api_key, today_str):
    existing = load_json(INTERVIEW_MCQ_FILE, [])
    if not isinstance(existing, list):
        existing = []
    if len([q for q in existing if q.get("date") == today_str]) >= DAILY_MCQ_COUNT:
        print(f"[HR MCQ] Already have German MCQs for {today_str}. Skipping.")
        return

    recent_qs = [q.get("qNl", "") for q in existing[:25]]
    prompt = f"""
Create EXACTLY {DAILY_MCQ_COUNT} fresh, realistic **German Customer Service & HR Job Interview MCQ cards** for {today_str}.
Mix levels: 1x B1, 3x B2, 1x C1. Avoid repeating: {json.dumps(recent_qs, ensure_ascii=False)}

Return ONLY a valid JSON array:
[
  {{
    "id": "de-ivq-{today_str}-1",
    "date": "{today_str}",
    "source": "SprachStark HR",
    "level": "B2",
    "qNl": "Natural German interview question",
    "qEg": "Egyptian Arabic translation",
    "options": ["DE option 1", "DE option 2", "DE option 3", "DE option 4"],
    "correct": 1,
    "explainNl": "Short German explanation",
    "explainEg": "Clear Egyptian Arabic explanation"
  }}
]
"""
    generated = call_gemini(api_key, prompt)
    cleaned = []
    for idx, q in enumerate(generated[:DAILY_MCQ_COUNT], start=1):
        if isinstance(q.get("options"), list) and len(q["options"]) == 4:
            q["id"] = f"de-ivq-{today_str}-{idx}"
            q["date"] = today_str
            q["source"] = "SprachStark HR"
            q["correct"] = int(q.get("correct", 0)) if int(q.get("correct", 0)) in (0, 1, 2, 3) else 0
            cleaned.append(q)
    if cleaned:
        save_json(INTERVIEW_MCQ_FILE, (cleaned + existing)[:120])
        print(f"[HR MCQ] Saved {len(cleaned)} new German HR MCQs for {today_str}.")


def generate_daily_hr_scripts(api_key, today_str):
    existing = load_json(HR_DAILY_FILE, {})
    if existing.get("date") == today_str and len(existing.get("accounts", {})) >= len(HR_ACCOUNTS):
        print(f"[HR Voice] Already generated German HR scripts for {today_str}. Skipping.")
        return

    accounts_map = dict(existing.get("accounts", {})) if existing.get("date") == today_str else {}
    for idx, (acc_key, acc_label, acc_focus) in enumerate(HR_ACCOUNTS, start=1):
        if acc_key in accounts_map:
            continue
        prompt = f"""
Create a fresh **6-question German HR Voice Interview script** for {today_str}:
Account: {acc_label} (Focus: {acc_focus}).
Use literal `{{NAME}}` placeholder in question 1 (`nl` and `eg`).
Formal polite German (`Sie/Ihnen`). Return ONLY valid JSON:
{{
  "label": "{acc_label}",
  "questions": [
    {{ "tag": "الترحيب والتعارف", "nl": "...", "eg": "...", "model": "...", "keywords": ["...", "..."] }}
  ]
}}
"""
        data = call_gemini(api_key, prompt)
        if isinstance(data.get("questions"), list) and len(data["questions"]) >= 4:
            accounts_map[acc_key] = {"label": acc_label, "questions": data["questions"][:6]}
            save_json(HR_DAILY_FILE, {"date": today_str, "accounts": accounts_map})
        if idx < len(HR_ACCOUNTS):
            time.sleep(1.5)
    print(f"[HR Voice] Saved {len(accounts_map)} German HR scripts for {today_str}.")


def main():
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("ERROR: GEMINI_API_KEY environment variable is missing.", file=sys.stderr)
        sys.exit(1)

    today_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    errors = []
    for name, fn in [("calls", generate_daily_calls), ("mcq", generate_daily_hr_mcqs), ("hr", generate_daily_hr_scripts)]:
        try:
            fn(api_key, today_str)
        except Exception as exc:
            print(f"ERROR in [{name}]: {exc}", file=sys.stderr)
            errors.append(name)
    if len(errors) == 3:
        sys.exit(1)


if __name__ == "__main__":
    main()

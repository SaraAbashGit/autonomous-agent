import os
import sys
import json
import subprocess
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

# ============================================================
# 1. מצב "הרצת קוד" - בשביל ה-exe
#    כשהתוכנה רצה כ-exe אין python.exe במחשב, ולכן ה-exe מריץ את עצמו
#    עם הדגל --run-code ומריץ את הקוד שקיבל.
# ============================================================
if len(sys.argv) >= 3 and sys.argv[1] == "--run-code":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    exec(sys.argv[2], {"__name__": "__main__"})
    sys.exit(0)

# ============================================================
# 2. הגדרות וטעינת .env
#    ב-exe קובץ ה-.env צריך להיות באותה תיקייה של ה-exe.
# ============================================================
IS_EXE = getattr(sys, "frozen", False)
APP_DIR = Path(sys.executable).parent if IS_EXE else Path(__file__).parent
load_dotenv(APP_DIR / ".env")

api_key = os.getenv("OPENAI_API_KEY")
model = os.getenv("MODEL")

if not api_key or not model:
    print("חסר OPENAI_API_KEY או MODEL בקובץ .env שליד התוכנה")
    input("לחצי Enter ליציאה...")
    sys.exit(1)

client = OpenAI(api_key=api_key)

MAX_STEPS = 10              # כמה צעדים (סבבי כלים) מותר לכל שאלה
MAX_OUTPUT_TOKENS = 4000    # מקסימום טוקנים לתשובה אחת של המודל
MAX_TOTAL_TOKENS = 200_000  # מקסימום טוקנים לכל השיחה
CODE_TIMEOUT = 30           # כמה שניות מותר לקוד לרוץ


# ============================================================
# 3. הכלי: הרצת קוד פייתון
# ============================================================
def exec_code(code: str) -> str:
    """מריצה קוד פייתון בתהליך נפרד ומחזירה את הפלט (stdout + stderr)."""
    if IS_EXE:
        cmd = [sys.executable, "--run-code", code]
    else:
        cmd = [sys.executable, "-c", code]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CODE_TIMEOUT,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
    except subprocess.TimeoutExpired:
        return f"Error: the code ran more than {CODE_TIMEOUT} seconds and was stopped."
    output = result.stdout + result.stderr
    return output if output.strip() else "(no output)"


exec_code_tool = {
    "type": "function",
    "name": "exec_code",
    "description": "Runs the given Python code in a subprocess and returns its output.",
    "parameters": {
        "type": "object",
        "properties": {
            "code": {
                "type": "string",
                "description": "The Python code to run.",
            }
        },
        "required": ["code"],
        "additionalProperties": False,
    },
    "strict": True,
}

TOOLS_REGISTERY = {"exec_code": exec_code}
tools = [exec_code_tool]

SYSTEM_PROMPT = """
אתה סוכן שעוזר למתכנתים .
כאשר המשתמש מבקש משימה של יצירה או פעולה על המחשב, בצע אותה עם הכלי exec_code.
תמיד השתמש ב-print() כדי להציג תוצאות.
לעולם אל תמציא פלט: אם הכלי החזיר פלט ריק או שגיאה, תקן את הקוד והרץ שוב, או דווח על הכשלון.
אל תקרא קבצי .env או קבצים בינאריים.
אם הפלט ריק או לא ברור, אל תנחש. הרץ שוב או דווח.
אסור לך להריץ קודים זדוניים.
אם המשתמש לא אישר הרצה (Not Approved), אל תנסה שוב. עצור ושאל אותו מה לעשות.
"""

# ============================================================
# 4. היומן (השיחה) וספירת טוקנים
# ============================================================
input_list = [{"role": "system", "content": SYSTEM_PROMPT}]
total_tokens = 0


def call_model():
    """קריאה אחת למודל - תמיד עם חשיבה ועם מגבלת טוקנים."""
    global total_tokens
    response = client.responses.create(
        model=model,
        input=input_list,
        tools=tools,
        reasoning={"effort": "medium", "summary": "detailed"},
        max_output_tokens=MAX_OUTPUT_TOKENS,
    )
    total_tokens += response.usage.total_tokens
    return response


def show_thoughts(response):
    """מדפיסה את סיכום המחשבות של המודל."""
    for item in response.output:
        if item.type == "reasoning":
            for part in item.summary:
                print(">>> Assistant thinks:\n", part.text)


# ============================================================
# 5. הלולאה הראשית - שאלה אחרי שאלה, עד q
# ============================================================
print(">>> Assistant: שלום, אני כאן כדי לעזור לך.\n ליציאה הקש q")

while True:
    user_input = input("\n>>> User: ").strip()
    if user_input == "q":
        break
    if not user_input:
        continue
    if total_tokens >= MAX_TOTAL_TOKENS:
        print(">>> הגעת למגבלת הטוקנים של השיחה. הקלידי q ליציאה.")
        continue

    input_list.append({"role": "user", "content": user_input})
    steps = 0

    try:
        # ---------- לולאה פנימית: חשיבה -> כלים -> חשיבה ... ----------
        while True:
            response = call_model()
            show_thoughts(response)

            # שומרים הכל ביומן (כולל reasoning) - אחרת gpt-5-mini מחזיר שגיאה
            input_list += response.output

            if response.output_text:
                print(">>> Assistant:", response.output_text)
            if response.status == "incomplete":
                print(">>> (התשובה נקטעה בגלל מגבלת הטוקנים)")

            function_calls = [item for item in response.output if item.type == "function_call"]
            if not function_calls:
                break  # אין כלים - המודל סיים לענות

            for fc in function_calls:
                args = json.loads(fc.arguments)
                print(f"\n>>> Tool use: {fc.name}")
                print("----- code -----")
                print(args.get("code", ""))
                print("----------------")

                # Human In The Loop - אישור לפני הרצה
                answer = input(">>> Approve? y/n: ").strip().lower()
                if answer == "y":
                    result = TOOLS_REGISTERY[fc.name](**args)
                    print(">>> Tool result:\n", result)
                else:
                    result = "Tool Call - Not Approved by the user"
                    print(">>> לא אושר - הקוד לא הורץ")

                # כל function_call חייב לקבל function_call_output
                input_list.append({
                    "type": "function_call_output",
                    "call_id": fc.call_id,
                    "output": result,
                })

            steps += 1
            print(f"[step {steps}/{MAX_STEPS} | tokens {total_tokens}]")
            if steps >= MAX_STEPS:
                print(">>> הגעתי למספר הצעדים המקסימלי. אפשר לשאול שוב או לנסח אחרת.")
                break
            if total_tokens >= MAX_TOTAL_TOKENS:
                print(">>> הגעתי למגבלת הטוקנים של השיחה.")
                break

    except Exception as e:
        print(">>> שגיאה:", e)

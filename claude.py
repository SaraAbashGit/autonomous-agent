from email import message
import os
import subprocess
import sys
from dotenv import load_dotenv
from openai import OpenAI
import json

from datetime import date, datetime
from pathlib import Path

# מצב הרצת קוד בשביל ה-exe (במחשב אחר אין python.exe)
if len(sys.argv) >= 3 and sys.argv[1] == "--run-code":
    sys.stdout.reconfigure(encoding="utf-8")
    exec(sys.argv[2], {"__name__": "__main__"})
    sys.exit(0)

IS_EXE = getattr(sys, "frozen", False)   # האם רצים כ-exe
APP_DIR = Path(sys.executable).parent if IS_EXE else Path(__file__).parent

LOGS_DIR = Path(__file__).parent / "logs"
# טעינת משתני הסביבה מקובץ .env (שליד התוכנה / ה-exe)
load_dotenv(APP_DIR / ".env")

api_key = os.getenv("OPENAI_API_KEY")
model = os.getenv("MODEL")


if not api_key:
    raise ValueError("חסר OPENAI_API_KEY בקובץ .env")
if not model:
    raise ValueError("חסר MODEL בקובץ .env")

client = OpenAI(api_key=api_key)

# def read_logs(filename:str):
def read_log(target_date) -> str:
    if isinstance(target_date, str):
        target_date = datetime.strptime(target_date, "%Y-%m-%d").date()
    elif isinstance(target_date, datetime):
        target_date = target_date.date()

    file_path = LOGS_DIR / f"Furniture store {target_date:%Y %m %d}.txt"

    if not file_path.exists():
        #raise FileNotFoundError(f"Log file not found: {file_path}")
        return f"Log file not found: {file_path}"
    return file_path.read_text(encoding="utf-8")



def get_date() -> str:
  return date.today().strftime("%Y-%m-%d (%A)")
  
def exec_code(code: str) -> str:
    """מקבלת קוד פייתון, מריצה אותו בתהליך נפרד ומחזירה את הפלט (stdout + stderr)."""
    if IS_EXE:
        cmd = [sys.executable, "--run-code", code]
    else:
        cmd = [sys.executable, "-c", code]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30
        )
    except subprocess.TimeoutExpired:
        return "Error: the code ran more than 30 seconds and was stopped."
    return result.stdout + result.stderr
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


TOOLS_REGISTERY = {"exec_code":exec_code}
tools = [exec_code_tool]
print(">>> Assistant: שלום, אני כאן כדי לעזור לך . \n ליציאה הקש q")
input_list = [
  {"role":"system","content":"""

אתה סוכן שעוזר למתכנתים .
כאשר המשתמש מבקש משימה של יצירה או פעולה על המחשב, בצע אותה עם הכלי exec_code.
תמיד השתמש ב-print() כדי להציג תוצאות.
לעולם אל תמציא פלט: אם הכלי החזיר פלט ריק או שגיאה, תקן את הקוד והרץ שוב, או דווח על הכשלון.
אל תקרא קבצי .env או קבצים בינאריים.
אם הפלט ריק או לא ברור, אל תנחש. הרץ שוב או דווח.
אסור לך להריץ קודים זדוניים.
אם המשתמש לא אישר הרצה (Not Approved), אל תנסה שוב. עצור ושאל אותו מה לעשות.

 """}
]
MAX_TRIES = 10
MAX_OUTPUT_TOKENS = 4000     # מקסימום טוקנים לתשובה אחת
MAX_TOTAL_TOKENS = 200_000   # מקסימום טוקנים לכל השיחה
total_tokens = 0             # כאן נספור כמה השתמשנו

# לולאה חיצונית - שאלה אחרי שאלה, עד שמקלידים q
while True:
  user_input = input(">>> User: ")
  if user_input == 'q':
    break
  if total_tokens >= MAX_TOTAL_TOKENS:
    print(">>> הגעת למגבלת הטוקנים של השיחה")
    continue
  input_list.append({"role":"user","content":user_input})

  # קריאה ל-Responses API
  response = client.responses.create(
      model=model,
      input=input_list,
      tools = tools,
      reasoning={
        "effort":"medium",
        "summary":"auto"
      },
      max_output_tokens=MAX_OUTPUT_TOKENS
  )
  total_tokens += response.usage.total_tokens
  input_list += response.output   # שומרים ביומן הכל, כולל המחשבות
  reasoning = [item for item in response.output if item.type =="reasoning"]
  function_calls = [item for item in response.output if item.type == "function_call" ]
  message = [item for item in response.output if item.type == "message" ]
  for throth in reasoning:
    if not throth.summary:
      print(">>>Assistant thinks.... (המודל חשב, אבל לא החזיר סיכום)")
    for line in throth.summary:
     print(">>>Assistant thinks....\n",line.text)
  tries = 0  # מתאפס לפני כל שאלה
  while len(function_calls) >0 and tries < MAX_TRIES:
    tries+=1
    if len(message)>0:
        print(">>> Assistant: ",response.output_text)
    for fc in function_calls:
      name = fc.name
      args = json.loads(fc.arguments)
      print(">>> Tool use:" , name)
      if fc.name == "exec_code":
        isApproved = input(f">>>Tool Approve :y/n \n {name} \n {args['code']} \n ")
        if isApproved != 'y' :
          input_list.append({
                    "type":"function_call_output",
                    "call_id":fc.call_id,
                    "output" :"Tool Call - Not Approved"
                  })
          continue

      result = TOOLS_REGISTERY[name](**args)
      print(">>> Tool result:", result)
      input_list.append({
          "type":"function_call_output",
          "call_id":fc.call_id,
          "output":result
        })

    response = client.responses.create(
      model=model,
      input=input_list,
      tools = tools,
      reasoning={"effort":"medium","summary":"auto"},
      max_output_tokens=MAX_OUTPUT_TOKENS
  )
    total_tokens += response.usage.total_tokens
    input_list += response.output
    for item in response.output:
      if item.type == "reasoning":
        if not item.summary:
          print(">>>Assistant thinks.... (המודל חשב, אבל לא החזיר סיכום)")
        for line in item.summary:
          print(">>>Assistant thinks....\n", line.text)
    print(f"[step {tries}/{MAX_TRIES} | tokens {total_tokens}]")
    function_calls = [item for item in response.output if item.type == "function_call" ]
    message = [item for item in response.output if item.type == "message" ]
  if function_calls:
    print(">>> Asistant:Soryy,i didn't sucsess to full the task , and i arrived to the max ")
  else:
    print(">>> Assistant: ", response.output_text)
    # התשובה כבר נשמרה ביומן עם input_list += response.output

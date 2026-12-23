from email import message
import os
from dotenv import load_dotenv
from openai import OpenAI
import json

from datetime import date, datetime
from pathlib import Path

LOGS_DIR = Path(__file__).parent / "logs"
# טעינת משתני הסביבה מקובץ .env
load_dotenv()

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

read_log_tool = {
  "type": "function",
  "name": "read_log",
  "description": "Reads the furniture store management system log file for a specific date and returns its lines.",
  "parameters": {
    "type": "object",
    "properties": {
      "target_date": {
        "type": "string",
        "description": "The date of the log file to read, in YYYY-MM-DD format (e.g. 2026-11-14)."
      }
    },
    "required": ["target_date"]
  }
}

def get_date() -> str:
  return date.today().strftime("%Y-%m-%d (%A)")
  
get_date_tool = {
    "type": "function",
    "name": "get_date",
    "description": "Returns today's date and weekday, e.g. '2026-11-19 (Thursday)'. Week starts on Sunday.",
    "parameters": {
        "type": "object",
        "properties": {},
        "required": [],
        "additionalProperties": False
    },
    "strict": True
}





TOOLS_REGISTERY = {"read_log" : read_log , "get_date": get_date}
tools = [read_log_tool, get_date_tool]
print(">>> Assistant: שלום, אני כאן כדי לעזור לך לבדוק את הלוגים במערכת. \n ליציאה הקש q")
input_list = [
  {"role":"system","content":"""
    אתה סוכן שעוזר בבדיקת לוגים למערכת
   read_log עליך להשתמש בכלי
   כדי לקבל את הלוגים של התאריך הרלוונטי
    עליך להחזיר סיכום של הלוגים עם נקודות שכדאי
    להתייחס אליהין בהתאם או לטיפול בעתיד
    """}
]
MAX_TRIES = 10

# לולאה חיצונית - שאלה אחרי שאלה, עד שמקלידים q
while True:
  user_input = input(">>> User: ")
  if user_input == 'q':
    break
  input_list.append({"role":"user","content":user_input})

  # קריאה ל-Responses API
  response = client.responses.create(
      model=model,
      input=input_list,
      tools = tools
  )
  function_calls = [item for item in response.output if item.type == "function_call" ]
  message = [item for item in response.output if item.type == "message" ]

  tries = 0  # מתאפס לפני כל שאלה
  while len(function_calls) >0 and tries < MAX_TRIES:
    tries+=1
    if len(message)>0:
        print(">>> Assistant: ",response.output_text)
        input_list.append({
                    "role":"assistant",
                    "content":response.output_text
                  })
    for fc in function_calls:
      name = fc.name
      args = json.loads(fc.arguments)
      print(">>> Tool use:" , name)
      input_list.append(fc)
      result = TOOLS_REGISTERY[name](**args)
      print(">>> Tool result:" , result)
      input_list.append({
          "type":"function_call_output",
          "call_id":fc.call_id,
          "output" :result
        })

    response = client.responses.create(
      model=model,
      input=input_list,
      tools = tools
  )
    function_calls = [item for item in response.output if item.type == "function_call" ]
    message = [item for item in response.output if item.type == "message" ]
  if function_calls:
    print(">>> Asistant:Soryy,i didn't sucsess to full the task , and i arrived to the max ")
  else:
    print(">>> Assistant: ", response.output_text)
    # שומרים את התשובה כדי שהמודל יזכור את השיחה בשאלה הבאה
    input_list.append({"role":"assistant","content":response.output_text})

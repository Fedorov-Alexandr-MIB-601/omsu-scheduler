from enum import Enum
from random import choices
import requests

class Models(Enum):
    GPT_6_Luna_Pro = "openai/gpt-6-luna-pro",
    GPT_6_1_Terra = "openai/gpt-6.1-terra"


class GenerativeModel:
    def __init__(self, api_key : str, model_id : str):
        self.api_key = api_key
        self.model_id = model_id
    
    def request_llm(self, payload):
        """Делает запрос к LLM через Polza AI. Возвращает json ответ в формате словаря"""
        url = 'https://api.polza.ai/api/v1/chat/completions'
        headers = {
            "Authorization": "Bearer " + self.api_key
        }
        response = None
        try:
            response = requests.post(url, json=payload, headers=headers)
        except ConnectionError as e:
            print(e)
        if response.status_code == 201 or response.status_code == 200:
            return response.json()
        else:
            print("Статус:", response.status_code)
            print("Тело ответа:", response.json())
            return None

    
    def generate_json(self, messages):
        """Возвращает полный json ответ от модели по полной истории сообщений"""
        payload = {
            "model": self.model_id,
            "messages": messages         
        }
        response = self.request_llm(payload)
        if response:
            return response
        else:
            return None
            

    
    def generate_text(self, messages):
        """Возвращает только текстовый ответ от модели по полной истории сообщений"""
        response = self.generate_json(messages)
        if response:
            return response['choices'][0]['message']['content']
        else:
            return None

    
    def primitive_generate_text(self, userInput: str):
        """Возвращает только текстовый ответ модели на одно сообщение без контекста"""
        response = self.generate_text(get_primitive_message_history(userInput))
        if response:
            return response
        else:
            return None

    def force_tool_call(self, messages, tools):
        """Возвращает только список принудительно вызванных функций"""
        payload = {
            "model": self.model_id,
            "messages": messages,
            "tools": tools,
              "tool_choice": "required"
        }
        response = self.request_llm(payload)
        if response:
            return response['choices'][0]['message']['tool_calls']
        else:
            return None

    def generate_text_or_tool_call(self, messages, tools):
        """Возвращает либо текстовый ответ, либо список вызванных функций в зависимости от того, что вернула модель"""
        payload = {
            "model": self.model_id,
            "messages": messages,
            "tools": tools,
                "tool_choice": "auto"
        }
        response = self.request_llm(payload)
        if response:
            if response['choices'][0]['message']['content'] is None:
                return ("tool_calls", response['choices'][0]['message']['tool_calls'])
            return ("text", response['choices'][0]['message']['content'])
        else:
            return None

def get_primitive_message_history(user_input: str):
    """Возвращает историю сообщений в формате, который принимает LLM"""
    return [{"role":"user", "content":user_input}]

def get_simple_message_history(system_prompt: str, user_input: str):
    """Возвращает историю сообщений в формате, который принимает LLM"""
    return [{"role":"system", "content":system_prompt}, {"role":"user", "content":user_input}]

def get_assistant_message(content: str):
    """Возвращает сообщение от ассистента в формате, который принимает LLM"""
    return {"role":"assistant", "content":content}

def get_user_message(content: str):
    """Возвращает сообщение от пользователя в формате, который принимает LLM"""
    return {"role":"user", "content":content}

def get_system_message(content: str):
    """Возвращает системное сообщение в формате, который принимает LLM"""
    return {"role":"system", "content":content}


if __name__ == "__main__":
    api_key = "pza_-nz1F-iAj_Mw6r0-flznCHczqq-WcZcE"
    model_id = Models.GPT_6_1_Terra.value
    llm = GenerativeModel(api_key=api_key, model_id=model_id)
    tools = [{
        "type": "function",
        "function": {
        "name": "get_schedule_for_today",
        "description": "Получить расписание на сегодня",
        "parameters": {}
        }
    }]
    print(llm.generate_text_or_tool_call(get_primitive_message_history("Узнать расписание на сегодня"), tools))
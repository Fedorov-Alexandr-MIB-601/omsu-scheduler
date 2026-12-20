from typing import Any
import requests

class OmsuGroupCache:
    def __init__(self, groups):
        self.groups = groups

    def is_group_exist(self, group_name) -> bool:
        for group in self.groups:
            if group['name'] == group_name:
                return True
        return False

    def get_group_id(self, group_name):
        for group in self.groups:
            if group['name'] == group_name:
                return group['id']
        return None

    def get_similiar_groups(self, segment : str) -> list[str]:
        result = []
        for group in self.groups:
            if segment in group['name']:
                result.append(group['name'])
        return result

    def get_similiar_groups2(self, segment0 : str, segment1 : str) -> list[str]:
        similiar0 = self.get_similiar_groups(segment0)
        similiar1 = self.get_similiar_groups(segment1)

        result = []
        for group0 in similiar0:
            for group1 in similiar1:
                if segment0 in group1 and segment1 in group0:
                    result.append(group0)
        return result

        

def fetch_groups() -> list[dict[str, Any]] | None:
    url = "https://eservice.omsu.ru/schedule/backend/dict/groups"

    try:
        response = requests.get(url, timeout=5)

        if response.status_code != 200:
            return []

        groups_response = response.json()

        if (
            groups_response is not None
            and groups_response.get("success") is True
        ):
            # Как и в Java, если data отсутствует или равен null,
            # результатом будет None.
            return groups_response.get("data")

        return []

    except (requests.RequestException, ValueError, AttributeError) as e:
        print(f"[Groups] Error: {e}")
        raise RuntimeError(e) from e


def fetch_schedule_for_group(group_id: int) -> dict[str, Any] | None:
    url = f"https://eservice.omsu.ru/schedule/backend/schedule/group/{group_id}"

    try:
        response = requests.get(url, timeout=5)

        if response.status_code == 200:
            # В отличие от Gson, requests.json() преобразует JSON
            # в стандартные типы Python — здесь ожидается словарь.
            return response.json()

        return None

    except (requests.RequestException, ValueError) as e:
        print(f"[Schedule] Error: {e}")
        return None

#{'id': 18742, 'name': 'МИБ-601-О-02', 'real_group_id': 15664}
if __name__ == "__main__":
    group_cache = OmsuGroupCache(fetch_groups())
    schedule = fetch_schedule_for_group(18742)
    for day in schedule['data']:
        if day['day'] == "23.12.2026":
            for lesson in day['lessons']:
                print(lesson)
    
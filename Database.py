import sqlite3

class DataBase:
    def __init__(self, filename):
        self.con = sqlite3.connect(filename)
        with self.con:
            self.con.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER,
                    group_name TEXT,
                    group_id INTEGER
                )
            """)
    def close(self):
        self.con.close()

    def add_user(self, user_id : int):
        self.con.execute(
            "INSERT INTO users (user_id, group_name, group_id) VALUES (?, ?, ?)",
            (user_id, "[NO_GROUP]", -1)
        )
        self.con.commit()
    def get_user(self, user_id : int):
        for user in self.con.execute(
            "SELECT id, user_id, group_name, group_id FROM users WHERE user_id = ?",
            (user_id,)
        ):
            return user
    def is_user_exist(self, user_id : int) -> bool:
        for user in self.con.execute(
            "SELECT id, user_id, group_name, group_id FROM users WHERE user_id = ?",
            (user_id,)
        ):
            return True
        return False

    def has_group(self, user_id) -> bool:
        if not self.is_user_exist(user_id):
            return False
        return self.get_user(user_id)[3] != -1

    def get_group(self, user_id) -> int:
            if not self.is_user_exist(user_id):
                return None
            return self.get_user(user_id)[3]

    def get_group_name(self, user_id) -> str:
        if not self.is_user_exist(user_id):
            return None
        return self.get_user(user_id)[2]
    
    def set_group(self, user_id : int, group_name : str, group_id : int):
        if not self.is_user_exist(user_id):
            return False

        self.con.execute(
            "UPDATE users SET group_name = ? WHERE user_id = ?",
            (group_name, user_id)
        )
        self.con.execute(
            "UPDATE users SET group_id = ? WHERE user_id = ?",
            (group_id, user_id)
        )
        self.con.commit()
        return True

    def reset_group(self, user_id):
        self.set_group(user_id, "[NO_GROUP]", -1)

if __name__ == "__main__":
    db = DataBase("app.db")
    db.close()
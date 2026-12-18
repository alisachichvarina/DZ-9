import threading
import time
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
engine = create_engine("postgresql+psycopg://postgres:postgres@localhost:5432/demo")
def setup_db():
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS seminar_tickets;"))
        conn.execute(text("""
            CREATE TABLE seminar_tickets (
                id INT PRIMARY KEY,
                status TEXT,
                version INT DEFAULT 0
            );
        """))
        conn.execute(text("INSERT INTO seminar_tickets (id, status) VALUES (1, 'free');"))
    print("\n[Setup] База данных подготовлена. Билет 1 свободен.")
def book_pessimistic(user):
    print(f"[{user}] Пытается забронировать (пессимистично)...")
    try:
        with engine.begin() as conn:
            conn.execute(text("SET LOCAL lock_timeout = '2s';"))
            status = conn.execute(
                text("SELECT status FROM seminar_tickets WHERE id = 1 FOR UPDATE")
            ).scalar()
            time.sleep(0.2) 
            if status != "free":
                print(f"[{user}] Уже занят! (статус: {status})")
            else:
                conn.execute(text("UPDATE seminar_tickets SET status = :s WHERE id = 1"),
                             {"s": f"booked_by_{user}"})
                print(f"[{user}] УСПЕХ! Билет забронирован.")
    except DBAPIError:
        print(f"[{user}] ОШИБКА: таймаут блокировки.")
def book_optimistic(user, max_retries=3):
    print(f"[{user}] Пытается забронировать (оптимистично)...")
    for attempt in range(1, max_retries + 1):
        try:
            with engine.begin() as conn:
                status, old_version = conn.execute(
                    text("SELECT status, version FROM seminar_tickets WHERE id = 1")
                ).fetchone()
                time.sleep(0.2)
                if status != "free":
                    print(f"[{user}] Уже занят! (статус: {status})")
                    return
                res = conn.execute(
                    text("""UPDATE seminar_tickets
                            SET status = :s, version = version + 1
                            WHERE id = 1 AND version = :v"""),
                    {"s": f"booked_by_{user}", "v": old_version})
                if res.rowcount:
                    print(f"[{user}] УСПЕХ! Билет забронирован.")
                    return
                print(f"[{user}] Конфликт версий (попытка {attempt}/{max_retries}). Повтор...")
        except DBAPIError:
            return
        time.sleep(0.1)
    print(f"[{user}] ИСЧЕРПАНЫ ПОПЫТКИ.")
def run_test(func, test_name):
    print(f"\n--- Тест: {test_name} ---")
    setup_db()
    threads = [threading.Thread(target=func, args=(f"User_{i}",)) for i in range(1, 6)]
    for t in threads: t.start()
    for t in threads: t.join()
    with engine.connect() as conn:
        status, version = conn.execute(
            text("SELECT status, version FROM seminar_tickets WHERE id = 1")).fetchone()
        print(f"--> ИТОГ: status='{status}', version={version}")
if __name__ == "__main__":
    run_test(book_optimistic, "Оптимистичное бронирование (5 потоков)")
    time.sleep(1)
    run_test(book_pessimistic, "Пессимистичное бронирование (5 потоков)")

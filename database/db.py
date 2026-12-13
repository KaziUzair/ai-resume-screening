
import mysql.connector
from mysql.connector import Error
from config import DB_CONFIG


def get_connection():
    try:
        connection = mysql.connector.connect(**DB_CONFIG)

        if connection.is_connected():
            return connection

    except Error as error:
        print(f"MySQL connection error: {error}")

    return None


def check_database():
    connection = get_connection()

    if connection:
        connection.close()
        return True

    return False

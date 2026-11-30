from getpass import getpass
import mysql.connector

password = getpass("Enter the container MySQL root password: ")

with mysql.connector.connect(
    host="127.0.0.1",
    port=3307,
    user="root",
    password=password
) as connection:
    print("Connected to MySQL!")

    with connection.cursor() as cursor:
        cursor.execute("SHOW DATABASES")
        for row in cursor:
            print(row[0])
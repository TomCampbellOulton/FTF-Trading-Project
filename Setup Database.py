import mysql.connector
import json
import os                       # To read the sets off the newest value list
from datetime import datetime   # To read the sets off the newest value list
import pandas as pd             # To read the sets off the newest value list

VALUE_LIST_DIRECTORY = "values/"
MONTHS = {"January":1, "February":2, "March":3, "April":4, "May":5, "June":6, "July":7, "August":8, "September":9, "October":10, "November":11, "December":12}
RARITIES = ["Common", "Rare", "Epic", "Legendary", "Elusive", "Default"]
STABILITIES = ["Rising", "Improving", "Doing Well", "Stable", "Fluctuating", "Struggling", "Receding", "Dropping", "Unstable"]
CONVERT_RARITIES_TO_SINGULAR = {"Commons":"Common", "Rares":"Rare", "Epics":"Epic", "Legendaries":"Legendary"}

# Get Login Data
with open("db_config.json") as f:
    config = json.load(f)

# Connect to MySQL using the config
conn = mysql.connector.connect(
    host=config["host"],
    user=config["user"],
    password=config["password"]
)

cursor = conn.cursor()

# Drop the database if it exists

cursor.execute("DROP DATABASE IF EXISTS FTF_Values_db")
cursor.execute("CREATE DATABASE IF NOT EXISTS FTF_Values_db")
cursor.execute("USE FTF_Values_db")

# Database in 3rd Normal Form - SLIGHTLY more space efficient
create_table_queries = ["""
CREATE TABLE IF NOT EXISTS dates (
    date_id int AUTO_INCREMENT PRIMARY KEY,
    date DATE
);""", """
CREATE TABLE IF NOT EXISTS rarities (
    rarity_id int AUTO_INCREMENT PRIMARY KEY,
    rarity VARCHAR(12)
);""","""
CREATE TABLE IF NOT EXISTS stabilities (
    stability_id int AUTO_INCREMENT PRIMARY KEY,
    stability VARCHAR(12)
);""","""

CREATE TABLE IF NOT EXISTS sets (
    set_id int AUTO_INCREMENT PRIMARY KEY,
    set_name VARCHAR(50) NOT NULL,
    rarity_id int,
    FOREIGN KEY (rarity_id) REFERENCES rarities(rarity_id)
);""","""

CREATE TABLE IF NOT EXISTS set_values (
    value_id int AUTO_INCREMENT PRIMARY KEY,
    date_id int,
    set_id int,
    set_value FLOAT(5,1),
    lower_range FLOAT(5,1),
    upper_range FLOAT(5,1),
    stability_id int,
    demand FLOAT(2,1),
    FOREIGN KEY (date_id) REFERENCES dates(date_id),
    FOREIGN KEY (stability_id) REFERENCES stabilities(stability_id),
    FOREIGN KEY (set_id) REFERENCES sets(set_id)
);
"""]

def insert(data, table, column_header):
    insert_query = f'''
    INSERT INTO {table} ({column_header})
    VALUES ("{data}");
    '''
    
    cursor.execute(insert_query)
    conn.commit()  # Commit the changes to save the data

# Make the tables
for create_table_query in create_table_queries:
    cursor.execute(create_table_query)
    conn.commit()  # Commit the changes to ensure the table is created


# Insert the fixed data
for rarity in RARITIES:
    insert(rarity, "rarities", "rarity")
for stability in STABILITIES:
    insert(stability, "stabilities", "stability")


# Now add all of the sets...
sets = {}
newest_files = {}
# Check the most recent value lists and use the set names from those
files = os.listdir(VALUE_LIST_DIRECTORY)
for filename in files:
    if filename.endswith(".csv"):
        try:
            # Split into date and rarity
            split_fname = filename.split("-")
            date_str = f"{split_fname[0]}-{ MONTHS[split_fname[1]] }-{split_fname[2]}"
            file_date = datetime.strptime(date_str, "%Y-%m-%d")
            rarity = split_fname[-1]

            if rarity not in newest_files or file_date > newest_files[rarity][0]:
                newest_files[rarity] = (file_date, filename)

        except Exception as e:
            print("Failed to process the following file:", filename, e)
# Now we have the newest files, lets get all the sets from them
for rarity, (date, filename) in newest_files.items():
    rarity = rarity.replace(".csv","")
    rarity = CONVERT_RARITIES_TO_SINGULAR[rarity]
    sets[rarity] = []
    df = pd.read_csv(f"{VALUE_LIST_DIRECTORY}{filename}", header=None, skiprows = 1)

    first_elements = df[0].apply(lambda x: str(x).split(",")[0])
    for el in first_elements:
        sets[rarity].append(el)

        # Get the rarity ID
        get_rarity_id = f"SELECT rarity_id FROM rarities WHERE rarity = '{rarity}';"
        cursor.execute(get_rarity_id)
        rarity_id = cursor.fetchone()
        try:
            rarity_id = int(rarity_id[0])
        except:
            continue
        
        cursor.fetchall() # Clear the cache? Fixes "Unread result found" error

        # Check to ensure it's NOT in the database already
        get_set_id = f'SELECT * FROM sets WHERE set_name = "{el}";'
        cursor.execute(get_set_id)
        set_id = cursor.fetchone()
        
        cursor.fetchall() # Clear the cache? Fixes "Unread result found" error

        if set_id == None:
            # Add them to the database here
            insert_query = f"""INSERT INTO sets (set_name, rarity_id) VALUES ("{el}", {rarity_id});"""
            
            cursor.execute(insert_query)
            conn.commit()  # Commit the changes to save the data

            
            cursor.fetchall()
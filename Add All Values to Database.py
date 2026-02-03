import pandas as pd
import mysql.connector
import os
import re
import json
import numpy as np

# Read database credentials from your JSON file
with open('db_config.json') as f:
    config = json.load(f)

# Establish the connection to MySQL
conn = mysql.connector.connect(
    host=config['host'],
    user=config['user'],
    password=config['password'],
    database=config['database']
)

cursor = conn.cursor()

# Helper function to check if a record exists and insert if not
def get_or_insert(query, params, insert_query, commit=True):
    print(f"Executing query: {query} with params {params}")
    cursor.execute(query, params)
    result = cursor.fetchone()
    
    if result:  # If the record exists, return its ID
        print(f"Record exists: {result}")
        return result[0]
    else:  # Insert the record and return the new ID
        print(f"Record does not exist. Inserting...")
        cursor.execute(insert_query, params)
        if commit:
            conn.commit()
        cursor.execute(query, params)  # Fetch the newly inserted ID
        return cursor.fetchone()[0]

# Helper function to convert month name to month number
def month_name_to_number(month_name):
    months = {
        'January': '01', 'February': '02', 'March': '03', 'April': '04',
        'May': '05', 'June': '06', 'July': '07', 'August': '08',
        'September': '09', 'October': '10', 'November': '11', 'December': '12'
    }
    return months.get(month_name.capitalize(), '01')  # Ensure capitalization to match full month names

# Function to handle Range values, convert them to lower and upper ranges
def parse_range(range_value):
    print(f"Parsing range value: {range_value}")
    
    # Handle NaN (np.nan or pd.NA) or any missing data
    if pd.isna(range_value):  # Check for NaN using pandas.isna()
        print("Range value is NaN. Returning None, None.")
        return None, None  # Return None for both if range is NaN
    
    if isinstance(range_value, str):
        # Try to evaluate the string as a tuple (e.g., '(480, 520)')
        try:
            range_value = eval(range_value)  # This should return a tuple like (480, 520)
            print(f"Evaluated range value as tuple: {range_value}")
        except:
            print(f"Failed to evaluate range value: {range_value}. Returning None, None.")
            return None, None  # If it's malformed, return None
    
    if isinstance(range_value, tuple) and len(range_value) == 2:
        print(f"Returning valid range: {range_value}")
        return range_value[0], range_value[1]  # Return the tuple as two values
    
    print(f"Returning None, None for invalid range value: {range_value}")
    return None, None  # If anything else goes wrong, return None

# Function to process each CSV file
def process_csv_folder(folder_path):
    for file_name in os.listdir(folder_path):
        if file_name.endswith('.csv'):
            print(f"\nFound file: {file_name}")

            # Extract date and rarity from filename using regex
            date_match = re.match(r'(\d{4})_(\w+)_\d{2}_(\w+).csv', file_name)
            if date_match:
                year, month, rarity = date_match.groups()
                month_number = month_name_to_number(month)
                date_str = f'{year}-{month_number}-01'  # Format: YYYY-MM-01

                print(f"Extracted from filename: Year: {year}, Month: {month} -> {month_number}, Rarity: {rarity}, Date String: {date_str}")

                # Get or insert the date_id
                date_id = get_or_insert(
                    "SELECT date_id FROM dates WHERE date = %s", 
                    (date_str,), 
                    "INSERT INTO dates (date) VALUES (%s)", 
                    commit=True
                )
                print(f"Date ID: {date_id}")

                # Get or insert the rarity_id
                rarity_id = get_or_insert(
                    "SELECT rarity_id FROM rarities WHERE rarity = %s", 
                    (rarity,), 
                    "INSERT INTO rarities (rarity) VALUES (%s)"
                )
                print(f"Rarity ID: {rarity_id}")

                # Read the CSV file
                csv_path = os.path.join(folder_path, file_name)
                try:
                    df = pd.read_csv(csv_path)
                    print(f"Successfully read {len(df)} rows from CSV.")
                except Exception as e:
                    print(f"Error reading CSV {file_name}: {e}")
                    continue  # Skip this file if there's a problem reading it

                # Convert NaN values to None (for MySQL NULL)
                df = df.applymap(lambda x: None if pd.isna(x) else x)

                # Check if the expected columns are present
                expected_columns = ['Name', 'Value', 'Range', 'Stability', 'Demand', 'Extra']
                missing_columns = [col for col in expected_columns if col not in df.columns]
                if missing_columns:
                    print(f"Error: Missing columns in CSV: {', '.join(missing_columns)}")
                    continue  # Skip this file if columns are missing

                # Loop through the rows and insert data
                for _, row in df.iterrows():
                    set_name = row['Name']
                    set_value = row['Value']
                    range_value = row['Range']
                    stability = row['Stability']
                    demand = row['Demand']
                    extra = row['Extra']

                    # Handle range value
                    lower_range, upper_range = parse_range(range_value)
                    print(f"Processing set: {set_name}, value: {set_value}, stability: {stability}, range: ({lower_range}, {upper_range})")

                    # Get or insert the stability_id
                    stability_id = get_or_insert(
                        "SELECT stability_id FROM stabilities WHERE stability = %s", 
                        (stability,), 
                        "INSERT INTO stabilities (stability) VALUES (%s)"
                    )

                    # Get or insert the set_id
                    set_id = get_or_insert(
                        "SELECT set_id FROM sets WHERE set_name = %s AND rarity_id = %s", 
                        (set_name, rarity_id), 
                        "INSERT INTO sets (set_name, rarity_id) VALUES (%s, %s)"
                    )

                    print(f"Set ID: {set_id}, Stability ID: {stability_id}")

                    # Check if the value already exists in set_values
                    cursor.execute(
                        """SELECT value_id FROM set_values 
                        WHERE date_id = %s AND set_id = %s AND set_value = %s""", 
                        (date_id, set_id, set_value)
                    )
                    result = cursor.fetchone()

                    if not result:  # If combination doesn't exist, insert it
                        insert_query = """
                        INSERT INTO set_values (date_id, set_id, set_value, lower_range, upper_range, stability_id, demand)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """
                        print(f"Inserting value for set: {set_name} (set_id {set_id}) with value: {set_value}")
                        cursor.execute(insert_query, (date_id, set_id, set_value, lower_range, upper_range, stability_id, demand))
                        conn.commit()
                        print(f"Added value for set: {set_name} (set_id {set_id}) on {date_str}.")
                    else:
                        print(f"Value for set: {set_name} (set_id {set_id}) already exists.")

# Run the script on the folder containing CSV files
folder_path = 'values/'  # Replace this with the path to your CSV folder
process_csv_folder(folder_path)

# Close the cursor and connection
cursor.close()
conn.close()

import sqlite3
from source.helpers.errors import errors, ErrorSeverity

errors.register("E013", "Failed to connect to SQLite database", ErrorSeverity.ERROR)
errors.register("E014", "No active database connection",        ErrorSeverity.ERROR)
errors.register("E015", "Failed to execute database query",     ErrorSeverity.ERROR)

class SQLiteConnector:
    def __init__(self, db_path):
        self.db_path = db_path
        self.connection = None

    def connect(self):
        try:
            self.connection = sqlite3.connect(self.db_path)
            return self.connection
        except sqlite3.Error as e:
            return errors("E013", f"Error connecting to SQLite database: {e}")
        
    def execute_query(self, query, params=None):
        """
        Executes an SQL query on the connected SQLite database.
        
        @param query : The SQL query to be executed.
        @param params : Optional parameters for parameterized queries.
        @return : The result of the query execution, or an error object if the execution fails.
        """
        if not self.connection:
            return errors("E014", "No active database connection.")
        try:
            cursor = self.connection.cursor()
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
                
            self.connection.commit()
            
            return cursor.fetchall()
        except sqlite3.Error as e:
            return errors("E015", f"Error executing query: {e}")

    def close(self):
        if self.connection:
            self.connection.close()
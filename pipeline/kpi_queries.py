import duckdb

con = duckdb.connect()  # in-memory database, nothing is saved

con.execute("""
    CREATE TABLE sales AS
    SELECT * FROM read_csv_auto('sample-data/cafe_sales_clean.csv')
""")

print("Revenue per month")
print(con.execute("""
    SELECT strftime("Transaction Date", '%Y-%m') AS month,
           SUM("Total Spent") AS revenue
    FROM sales
    WHERE "Transaction Date" IS NOT NULL
    GROUP BY month
    ORDER BY month
""").df())

print("\nTop items by revenue")
print(con.execute("""
    SELECT Item,
           SUM(Quantity) AS units_sold,
           SUM("Total Spent") AS revenue
    FROM sales
    WHERE Item <> 'Unknown'
    GROUP BY Item
    ORDER BY revenue DESC
""").df())

print("\nRevenue by weekday")
print(con.execute("""
    SELECT dayname("Transaction Date") AS weekday,
           SUM("Total Spent") AS revenue
    FROM sales
    WHERE "Transaction Date" IS NOT NULL
    GROUP BY weekday
    ORDER BY revenue DESC
""").df())
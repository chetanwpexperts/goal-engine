-- Tables the papers' questions use that the practice setup doesn't create (same on every engine).
DROP TABLE IF EXISTS projects;
CREATE TABLE projects (proj_id INT PRIMARY KEY, proj_name VARCHAR(80) NOT NULL, dept_id INT, budget DECIMAL(12,2), status VARCHAR(20) NOT NULL);
INSERT INTO projects VALUES (1, 'Apollo', 10, 500000, 'active'), (2, 'Atlas', 20, 200000, 'closed'), (3, 'Beacon', 30, 150000, 'active');

-- Papers 2-5: what their questions need beyond the practice setup (same text on every engine; JSON becomes JSONB on
-- PostgreSQL in run.py). Every order has its items, so "total doesn't match its items" has one reading.
ALTER TABLE customers ADD COLUMN full_name VARCHAR(100);
ALTER TABLE customers ADD COLUMN signup_date DATE;
UPDATE customers SET full_name = name;
UPDATE customers SET signup_date = '2024-11-02' WHERE customer_id = 1;
UPDATE customers SET signup_date = '2025-01-20' WHERE customer_id = 2;
UPDATE customers SET signup_date = '2025-12-28' WHERE customer_id = 3;
UPDATE customers SET signup_date = '2025-11-01' WHERE customer_id = 4;
UPDATE customers SET signup_date = '2025-07-01' WHERE customer_id = 5;
INSERT INTO customers (customer_id, name, city, full_name, signup_date) VALUES
(11, 'Pune Buyer 01', 'Pune', 'Pune Buyer 01', '2024-05-02'),
(12, 'Pune Buyer 02', 'Pune', 'Pune Buyer 02', '2024-05-03'),
(13, 'Pune Buyer 03', 'Pune', 'Pune Buyer 03', '2024-05-04'),
(14, 'Pune Buyer 04', 'Pune', 'Pune Buyer 04', '2024-05-05'),
(15, 'Pune Buyer 05', 'Pune', 'Pune Buyer 05', '2024-05-06'),
(16, 'Pune Buyer 06', 'Pune', 'Pune Buyer 06', '2024-05-07'),
(17, 'Pune Buyer 07', 'Pune', 'Pune Buyer 07', '2024-05-08'),
(18, 'Pune Buyer 08', 'Pune', 'Pune Buyer 08', '2024-05-09'),
(19, 'Pune Buyer 09', 'Pune', 'Pune Buyer 09', '2024-05-10'),
(20, 'Pune Buyer 10', 'Pune', 'Pune Buyer 10', '2024-05-11'),
(21, 'Pune Buyer 11', 'Pune', 'Pune Buyer 11', '2024-05-12'),
(22, 'Pune Buyer 12', 'Pune', 'Pune Buyer 12', '2024-05-13'),
(23, 'Pune Buyer 13', 'Pune', 'Pune Buyer 13', '2024-05-14'),
(24, 'Pune Buyer 14', 'Pune', 'Pune Buyer 14', '2024-05-15'),
(25, 'Pune Buyer 15', 'Pune', 'Pune Buyer 15', '2024-05-16'),
(26, 'Pune Buyer 16', 'Pune', 'Pune Buyer 16', '2024-05-17'),
(27, 'Pune Buyer 17', 'Pune', 'Pune Buyer 17', '2024-05-18'),
(28, 'Pune Buyer 18', 'Pune', 'Pune Buyer 18', '2024-05-19'),
(29, 'Pune Buyer 19', 'Pune', 'Pune Buyer 19', '2024-05-20'),
(30, 'Pune Buyer 20', 'Pune', 'Pune Buyer 20', '2024-05-21'),
(31, 'Pune Buyer 21', 'Pune', 'Pune Buyer 21', '2024-05-22'),
(32, 'Pune Buyer 22', 'Pune', 'Pune Buyer 22', '2024-05-23'),
(33, 'Pune Buyer 23', 'Pune', 'Pune Buyer 23', '2024-05-24'),
(34, 'Pune Buyer 24', 'Pune', 'Pune Buyer 24', '2024-05-25'),
(35, 'Pune Buyer 25', 'Pune', 'Pune Buyer 25', '2024-05-26'),
(36, 'Pune Buyer 26', 'Pune', 'Pune Buyer 26', '2024-05-27');

DROP TABLE IF EXISTS products;
CREATE TABLE products (product_id INT PRIMARY KEY, product_name VARCHAR(100) NOT NULL, category VARCHAR(50) NOT NULL, price DECIMAL(10,2) NOT NULL);
INSERT INTO products VALUES
(501, 'Laptop Pro 14', 'Electronics', 1800.00),
(502, 'Mouse PRO', 'Electronics', 750.00),
(503, 'Desk Lamp', 'Home', 600.00),
(504, 'Wireless Keyboard', 'Electronics', 950.00),
(505, 'Office Chair Pro', 'Furniture', 2500.00),
(506, 'USB Cable', 'Electronics', 300.00);

ALTER TABLE orders ADD COLUMN items_json JSON;
INSERT INTO orders (order_id, customer_id, order_date, total_amount, status) VALUES
(1011, 1, '2026-01-20 13:00:00', 1550.00, 'Completed'),
(1012, 2, '2026-02-01 10:00:00', 1250.00, 'Returned'),
(1013, 4, '2026-02-03 16:30:00', 300.00, 'Returned'),
(1014, 3, CURRENT_TIMESTAMP - INTERVAL '5' DAY, 800.00, 'Pending'),
(1015, 4, '2026-06-15 14:30:00', 1200.00, 'Completed'),
(1016, 1, '2024-08-09 10:00:00', 400.00, 'Cancelled'),
(1017, 2, '2026-05-14 11:00:00', 950.00, 'Completed');
INSERT INTO order_items (item_id, order_id, product_id, quantity, unit_price) VALUES
(6, 1011, 504, 1, 950.00), (7, 1011, 506, 2, 300.00),
(8, 1012, 504, 1, 950.00), (9, 1012, 506, 1, 300.00),
(10, 1013, 506, 1, 300.00),
(11, 1014, 503, 1, 600.00), (12, 1014, 506, 1, 200.00),
(13, 1015, 502, 1, 1200.00),
(14, 1017, 504, 1, 950.00),
(15, 1003, 503, 2, 600.00),
(16, 1006, 505, 1, 3100.00),
(17, 1008, 505, 1, 2500.00),
(18, 1009, 501, 1, 1800.00), (19, 1009, 502, 1, 1200.00),
(20, 1010, 503, 1, 600.00), (21, 1010, 506, 1, 300.00);
UPDATE orders SET items_json = '[{"sku": "A1", "qty": 2, "price": 50}, {"sku": "B2", "qty": 1, "price": 30}]' WHERE order_id = 1001;
UPDATE orders SET items_json = '[{"sku": "A1", "qty": 1, "price": 50}]' WHERE order_id = 1002;

DROP TABLE IF EXISTS promos;
CREATE TABLE promos (promo_id INT PRIMARY KEY, start_date DATE NOT NULL, end_date DATE NOT NULL);
INSERT INTO promos VALUES (1, '2026-01-01', '2026-01-10'), (2, '2026-01-08', '2026-01-15'), (3, '2026-01-16', '2026-01-20'),
(4, '2026-01-18', '2026-01-30'), (5, '2026-02-01', '2026-02-05');

INSERT INTO sales (sale_id, rep_id, region, sale_date, revenue) VALUES
(7, 10, 'North', '2026-02-10', 4000.00), (8, 12, 'South', '2026-02-15', 2000.00), (9, 11, 'North', '2026-03-05', 9000.00),
(10, 10, 'North', '2026-03-20', 95000.00), (11, 12, 'South', '2026-03-21', 40000.00), (12, 12, 'South', '2026-04-02', 60000.00);

ALTER TABLE employees ADD COLUMN name VARCHAR(100);
UPDATE employees SET name = CONCAT(first_name, ' ', last_name);

DROP TABLE IF EXISTS user_logins;
CREATE TABLE user_logins (user_id INT NOT NULL, login_timestamp TIMESTAMP NOT NULL);
INSERT INTO user_logins VALUES (1, '2026-01-01 09:00:00'), (1, '2026-01-01 18:00:00'), (1, '2026-01-02 08:00:00'),
(1, '2026-01-03 22:00:00'), (1, '2026-01-05 10:00:00'), (1, '2026-01-06 10:00:00'),
(2, '2026-01-10 09:00:00'), (2, '2026-01-11 09:00:00'), (2, '2026-01-12 09:00:00'), (2, '2026-01-13 23:30:00'),
(2, '2026-01-20 09:00:00');

DROP TABLE IF EXISTS transactions;
CREATE TABLE transactions (txn_id INT PRIMARY KEY, account_id INT NOT NULL, txn_type VARCHAR(20) NOT NULL, amount DECIMAL(10,2) NOT NULL, txn_time TIMESTAMP NOT NULL);
INSERT INTO transactions VALUES (1, 1, 'DEPOSIT', 100.00, '2026-01-01 09:00:00'), (2, 1, 'WITHDRAWAL', 30.00, '2026-01-02 09:00:00'),
(3, 1, 'WITHDRAWAL', 90.00, '2026-01-03 09:00:00'), (4, 1, 'DEPOSIT', 50.00, '2026-01-04 09:00:00'),
(5, 2, 'DEPOSIT', 200.00, '2026-01-01 10:00:00'), (6, 2, 'WITHDRAWAL', 50.00, '2026-01-02 10:00:00');

DROP TABLE IF EXISTS events;
CREATE TABLE events (user_id INT NOT NULL, event_time TIMESTAMP NOT NULL);
INSERT INTO events VALUES (1, '2026-01-01 10:00:00'), (1, '2026-01-01 10:10:00'), (1, '2026-01-01 10:50:00'), (1, '2026-01-01 11:05:00'),
(2, '2026-01-01 09:00:00'), (2, '2026-01-01 09:45:00'), (2, '2026-01-01 09:50:00');

DROP TABLE IF EXISTS bookings;
CREATE TABLE bookings (room_id INT NOT NULL, check_in DATE NOT NULL, check_out DATE NOT NULL);
INSERT INTO bookings VALUES (1, '2026-01-01', '2026-01-05'), (1, '2026-01-04', '2026-01-08'), (1, '2026-01-08', '2026-01-10'),
(1, '2026-01-15', '2026-01-18'), (2, '2026-01-02', '2026-01-03'), (2, '2026-01-05', '2026-01-06');


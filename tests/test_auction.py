from app import app, db, calculate_double_auction

# --- 1. UNIT TESTS (Fast, isolated math checks) ---
def test_double_auction_mid_price():
    # Buys sorted: [105, 100, 95], Sells sorted: [90, 98, 110]
    # Pairs: (105 >= 90) match, (100 >= 98) match, (95 >= 110) stop -> k = 2
    # Mid-price of 2nd pair = (100 + 98) / 2 = 99.0
    price, units = calculate_double_auction([95, 105, 100], [110, 90, 98])
    assert units == 2
    assert price == 99.0

def test_double_auction_no_match():
    price, units = calculate_double_auction([80, 85], [90, 95])
    assert units == 0
    assert price is None

# --- 2. INTEGRATION TEST (Web routes + Database) ---
def test_full_order_and_clear_flow():
    app.config["TESTING"] = True
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    with app.app_context():
        db.create_all()
        client = app.test_client()

        client.post("/order", data={"trader": "Alice", "side": "BUY", "price": "102"})
        client.post("/order", data={"trader": "Bob", "side": "SELL", "price": "98"})
        client.post("/clear")

        resp = client.get("/")
        assert b"100.00" in resp.data  # (102 + 98) / 2 = 100.00

import os
from flask import Flask, render_template, request, redirect, url_for, jsonify
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
application = app  # Default WSGI callable expected by AWS Elastic Beanstalk

# Reads AWS RDS URL from environment variable; falls back to local SQLite for Day 1 dev
db_url = os.environ.get("DATABASE_URL", "sqlite:///local_auction.db")
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = db_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

# --- DATABASE TABLES ---
class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    trader = db.Column(db.String(50), nullable=False)
    side = db.Column(db.String(10), nullable=False)     # 'BUY' or 'SELL'
    price = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), default="OPEN")   # 'OPEN' or 'MATCHED'

class AuctionResult(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    clearing_price = db.Column(db.Float, nullable=False)
    matched_units = db.Column(db.Integer, nullable=False)

with app.app_context():
    db.create_all()

# --- PURE DOUBLE AUCTION ENGINE (EASY TO UNIT TEST) ---
def calculate_double_auction(buy_prices, sell_prices):
    """
    Takes lists of 1-unit buy and sell prices.
    Sorts Buys descending, Sells ascending.
    Matches while Buy[i] >= Sell[i].
    Final Price = Mid-price of last matched pair: (Buy[k-1] + Sell[k-1]) / 2
    """
    sorted_buys = sorted(buy_prices, reverse=True)
    sorted_sells = sorted(sell_prices)

    k = 0
    for b, s in zip(sorted_buys, sorted_sells):
        if b >= s:
            k += 1
        else:
            break

    if k == 0:
        return None, 0  # No crossing orders

    final_price = (sorted_buys[k - 1] + sorted_sells[k - 1]) / 2.0
    return round(final_price, 2), k

# --- WEB ROUTES ---
@app.route("/", methods=["GET"])
def index():
    open_buys = Order.query.filter_by(side="BUY", status="OPEN").order_by(Order.price.desc()).all()
    open_sells = Order.query.filter_by(side="SELL", status="OPEN").order_by(Order.price.asc()).all()
    last_result = AuctionResult.query.order_by(AuctionResult.id.desc()).first()
    return render_template("index.html", buys=open_buys, sells=open_sells, result=last_result)

@app.route("/order", methods=["POST"])
def add_order():
    trader = request.form.get("trader", "Trader").strip() or "Trader"
    side = request.form.get("side")
    price = float(request.form.get("price"))
    if side in ("BUY", "SELL") and price > 0:
        db.session.add(Order(trader=trader, side=side, price=price))
        db.session.commit()
    return redirect(url_for("index"))

@app.route("/clear", methods=["POST"])
def clear_auction():
    open_buys = Order.query.filter_by(side="BUY", status="OPEN").order_by(Order.price.desc()).all()
    open_sells = Order.query.filter_by(side="SELL", status="OPEN").order_by(Order.price.asc()).all()

    final_price, k = calculate_double_auction(
        [o.price for o in open_buys],
        [o.price for o in open_sells]
    )

    if k > 0:
        for i in range(k):
            open_buys[i].status = "MATCHED"
            open_sells[i].status = "MATCHED"
        db.session.add(AuctionResult(clearing_price=final_price, matched_units=k))
        db.session.commit()

    return redirect(url_for("index"))

@app.route("/reset", methods=["POST"])
def reset_all():
    db.session.query(Order).delete()
    db.session.query(AuctionResult).delete()
    db.session.commit()
    return redirect(url_for("index"))

# --- INTEGRATED MONITORING ENDPOINT (DevOps Trait 3) ---
@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "healthy",
        "open_orders": Order.query.filter_by(status="OPEN").count(),
        "total_auctions_cleared": AuctionResult.query.count()
    }), 200

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)

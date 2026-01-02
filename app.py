from werkzeug.utils import secure_filename
from flask import Flask, request, abort, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import os
from dotenv import load_dotenv
from linebot import LineBotApi, WebhookHandler
from linebot.exceptions import InvalidSignatureError
from linebot.models import (
    MessageEvent, TextMessage, TextSendMessage, 
    TemplateSendMessage, CarouselTemplate, CarouselColumn, URITemplateAction
)

load_dotenv()
app = Flask(__name__)
UPLOAD_FOLDER = 'static/uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

line_bot_api = LineBotApi(os.getenv('LINE_CHANNEL_ACCESS_TOKEN'))
handler = WebhookHandler(os.getenv('LINE_CHANNEL_SECRET'))

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///stock.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    price = db.Column(db.Integer, nullable=False)
    stock = db.Column(db.Integer, default=0)
    image_file = db.Column(db.String(100), nullable=True)

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'))
    user_name = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.now)
    product = db.relationship('Product', backref='orders')

@app.route('/secret-stock-manager-777', methods=['GET', 'POST'])
def admin():
    if request.method == 'POST':
        name = request.form.get('name')
        price = request.form.get('price')
        stock = request.form.get('stock')
        file = request.files.get('item_image')
        img_name = None
        if file and file.filename:
            img_name = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], img_name))
        db.session.add(Product(name=name, price=int(price), stock=int(stock), image_file=img_name))
        db.session.commit()
        return redirect(url_for('admin'))
    prods = Product.query.all()
    ords = Order.query.order_by(Order.created_at.desc()).all()
    html = '<html><body style="font-family:sans-serif;padding:20px;">'
    html += '<h2>Admin</h2><form method="POST" enctype="multipart/form-data">'
    html += '<input type="text" name="name" placeholder="Name" required><br>'
    html += '<input type="number" name="price" placeholder="Price" required><br>'
    html += '<input type="number" name="stock" placeholder="Stock" required><br>'
    html += '<input type="file" name="item_image"><br><input type="submit" value="Save"></form><hr>'
    html += '<h3>Stocks</h3><table border="1" style="width:100%;"><tr><th>Name</th><th>Price</th><th>Stock</th><th>Action</th></tr>'
    for p in prods:
        html += f'<tr><td>{p.name}</td><td>{p.price}</td><td>{p.stock}</td><td><a href="/delete/{p.id}" style="color:red;">Delete</a></td></tr>'
    html += '</table><h3>Orders</h3><table border="1" style="width:100%;"><tr><th>Time</th><th>User</th><th>Item</th></tr>'
    for o in ords:
        p_name = o.product.name if o.product else "Deleted"
        html += f'<tr><td>{o.created_at.strftime("%H:%M")}</td><td>{o.user_name}</td><td>{p_name}</td></tr>'
    return html + '</table></body></html>'

@app.route('/delete/<int:product_id>')
def delete_product(product_id):
    p = Product.query.get_or_404(product_id)
    db.session.delete(p)
    db.session.commit()
    return redirect(url_for('admin'))

@app.route('/view')
def view_only():
    prods = Product.query.all()
    html = '<html><head><script src="https://static.line-scdn.net/liff/edge/2/sdk.js"></script></head><body>'
    html += '<script>async function main(){await liff.init({liffId:"2008809966-4r04D63y"});if(!liff.isLoggedIn()){liff.login();}else{const p=await liff.getProfile();document.getElementById("u").innerText=p.displayName;document.querySelectorAll(".ob").forEach(b=>{b.href+="?user_name="+encodeURIComponent(p.displayName);});}}main();</script>'
    html += '<p id="u" style="text-align:right;"></p><h1>Catalog</h1>'
    for p in prods:
        btn = f'<a href="/order/{p.id}" class="ob" style="background:green;color:white;padding:5px;">Order</a>' if p.stock > 0 else 'SOLD OUT'
        html += f'<div style="border:1px solid #ccc;padding:10px;margin-bottom:10px;"><b>{p.name}</b> {btn}</div>'
    return html + '</body></html>'

@app.route('/order/<int:product_id>')
def place_order(product_id):
    user = request.args.get('user_name', 'Unknown')
    p = Product.query.get_or_404(product_id)
    if p.stock > 0:
        p.stock -= 1
        db.session.add(Order(product_id=p.id, user_name=user))
        db.session.commit()
        return f'Success {user}. <a href="/view">Back</a>'
    return 'No stock'

@app.route("/callback", methods=['POST'])
def callback():
    signature = request.headers['X-Line-Signature']
    body = request.get_data(as_text=True)
    try: handler.handle(body, signature)
    except: abort(400)
    return 'OK'

@handler.add(MessageEvent, message=TextMessage)
def handle_message(event):
    if event.message.text == "在庫":
        prods = Product.query.all()[:10]
        if not prods:
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text="No stock"))
            return
        cols = [CarouselColumn(thumbnail_image_url=f"https://apparel-cycal.com/static/uploads/{p.image_file}" if p.image_file else "https://apparel-cycal.com/static/default.jpg", title=p.name[:40], text=f"Stock:{p.stock}", actions=[URITemplateAction(label='View', uri="https://liff.line.me/2008809966-4r04D63y")]) for p in prods]
        line_bot_api.reply_message(event.reply_token, TemplateSendMessage(alt_text='Stock', template=CarouselTemplate(columns=cols)))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(host='0.0.0.0', port=5000)

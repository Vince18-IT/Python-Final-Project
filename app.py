import os
import sys
import base64
sys.path.insert(0, 'db/')

from flask import Flask, render_template, request, redirect, url_for, session, flash
from db.dbhelper import (
    deleterecord, getall, getrecord, updateproduct,
    addproduct, checkout, createDB, get_sales_history
)

app: any = Flask(__name__)
app.secret_key = 'febe9854-9ac3-40d2-ab41-49a973d61446'
createDB()

@app.after_request
def after_request(response) -> None:
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    return response

@app.route('/')
def index() -> None:
    if 'email' in session:
        return redirect(url_for('main'))
    return render_template('index.html')


@app.route("/main")
def main() -> None:
    if 'email' not in session:
        return redirect(url_for('index'))
    products: list = getall("products")
    cart: list = session.get('cart', [])
    total: float = sum(item['price'] * item['qty'] for item in cart)
    receipt = session.pop('receipt', None)
    return render_template("main.html", plist=products, cart=cart, total=total, receipt=receipt)

@app.route("/userlogin", methods=['POST'])
def userlogin() -> None:
    email: str = request.form['email']
    password: str = request.form['password']
    user: list = getrecord('users', email=email, password=password)

    if len(user) > 0:
        session['email'] = email
        flash("Login Successful")
        return redirect(url_for('main'))
    else:
        flash("Login Failed! Credentials do not match.")
        return redirect(url_for('index'))

@app.route("/logout")
def logout() -> None:
    session.clear()
    flash("You logged out. Salamat kaayo ha!")
    return redirect(url_for('index'))

@app.route("/scan/<product_id>")
def scan_product(product_id):
    if 'email' not in session:
        return redirect(url_for('index'))

    res = getrecord("products", product_id=product_id.strip())
    if len(res) == 0:
        flash("Product not found!")
        return redirect(url_for('main'))

    product = res[0]
    if product['stock'] <= 0:
        flash(f"{product['name']} is out of stock!")
        return redirect(url_for('main'))

    cart = session.get('cart', [])
    found = False
    for item in cart:
        if item['product_id'] == product['product_id']:
            if item['qty'] + 1 <= product['stock']:
                item['qty'] += 1
            else:
                flash(f"Only {product['stock']} left in stock for {product['name']}!")
            found = True
            break

    if not found:
        cart.append({
            "product_id": product['product_id'],
            "name": product['name'],
            "price": float(product['price']),
            "image": product['image'],
            "qty": 1
        })

    session['cart'] = cart
    return redirect(url_for('main'))

@app.route("/cart/<action>/<product_id>")
def update_cart(action, product_id):
    if 'email' not in session:
        return redirect(url_for('index'))

    cart = session.get('cart', [])
    res = getrecord("products", product_id=product_id)
    max_stock = res[0]['stock'] if len(res) > 0 else 0

    for item in cart:
        if item['product_id'] == product_id:
            if action == "plus" and item['qty'] + 1 <= max_stock:
                item['qty'] += 1
            elif action == "minus":
                item['qty'] -= 1
            break

    session['cart'] = [item for item in cart if item['qty'] > 0]
    return redirect(url_for('main'))

@app.route("/checkout", methods=['POST'])
def process_checkout():
    if 'email' not in session:
        return redirect(url_for('index'))

    cart = session.get('cart', [])
    if len(cart) == 0:
        flash("Cart is empty!")
        return redirect(url_for('main'))

    total = sum(item['price'] * item['qty'] for item in cart)
    cash_received = float(request.form.get('cash_received', 0))

    if cash_received < total:
        flash("Insufficient cash received!")
        return redirect(url_for('main'))

    change_amount = cash_received - total

    if checkout(cart, total, cash_received, change_amount):
        session['receipt'] = {
            "items": cart,
            "total": total,
            "cash": cash_received,
            "change": change_amount
        }
        session['cart'] = []
    else:
        flash("Checkout failed! Please check product stock.")

    return redirect(url_for('main'))

@app.route("/inventory")
def inventory() -> None:
    if 'email' not in session:
        return redirect(url_for('index'))
    products: list = getall("products")
    return render_template("inventory.html", plist=products)

@app.route("/addproduct", methods=['POST'])
def add_product():
    if 'email' not in session:
        return redirect(url_for('index'))

    product_id = request.form['product_id'].strip()
    name = request.form['name'].strip()
    category = request.form['category'].strip()
    sold_by = request.form['sold_by'].strip()
    price = float(request.form['price'])
    stock = int(request.form['stock'])
    image_data = request.form.get('image', '')
    image_file = request.files.get('image_file')

    existing_product = getrecord('products', product_id=product_id)
    if len(existing_product) > 0:
        flash("Failed to add: Product ID already exists!")
        return redirect(url_for('inventory'))

    image_path = ""
    if image_data and "," in image_data:
        os.makedirs("static/images", exist_ok=True)
        header, encoded = image_data.split(",", 1)
        file_path = f"static/images/{product_id}.jpg"
        with open(file_path, "wb") as f:
            f.write(base64.b64decode(encoded))
        image_path = f"images/{product_id}.jpg"
    elif image_file and image_file.filename != "":
        os.makedirs("static/images", exist_ok=True)
        ext = os.path.splitext(image_file.filename)[1] or ".jpg"
        file_path = f"static/images/{product_id}{ext}"
        image_file.save(file_path)
        image_path = f"images/{product_id}{ext}"

    if addproduct(product_id=product_id, name=name, category=category, sold_by=sold_by, price=price, stock=stock, image=image_path):
        flash("Product added successfully!")
    else:
        flash("Failed to add product.")
    return redirect(url_for('inventory'))

@app.route("/updateproduct", methods=['POST'])
def update_product():
    if 'email' not in session:
        return redirect(url_for('index'))

    product_id = request.form['product_id'].strip()
    name = request.form['name'].strip()
    category = request.form['category'].strip()
    sold_by = request.form['sold_by'].strip()
    price = float(request.form['price'])
    stock = int(request.form['stock'])
    image_data = request.form.get('image', '')
    image_file = request.files.get('image_file')
    remove_image = request.form.get('remove_image', '0')

    update_fields = {
        "name": name,
        "category": category,
        "sold_by": sold_by,
        "price": price,
        "stock": stock
    }

    if remove_image == "1":
        product = getrecord("products", product_id=product_id)
        if len(product) > 0 and product[0]['image']:
            file_path = os.path.join("static", product[0]['image'])
            if os.path.exists(file_path):
                os.remove(file_path)
        update_fields["image"] = ""
    elif image_data and "," in image_data:
        os.makedirs("static/images", exist_ok=True)
        header, encoded = image_data.split(",", 1)
        file_path = f"static/images/{product_id}.jpg"
        with open(file_path, "wb") as f:
            f.write(base64.b64decode(encoded))
        update_fields["image"] = f"images/{product_id}.jpg"
    elif image_file and image_file.filename != "":
        os.makedirs("static/images", exist_ok=True)
        ext = os.path.splitext(image_file.filename)[1] or ".jpg"
        file_path = f"static/images/{product_id}{ext}"
        image_file.save(file_path)
        update_fields["image"] = f"images/{product_id}{ext}"

    if updateproduct(product_id, **update_fields):
        flash("Product updated successfully!")
    else:
        flash("Failed to update product.")
    return redirect(url_for('inventory'))

@app.route("/deleteproduct/<product_id>")
def delete_product(product_id):
    if 'email' not in session:
        return redirect(url_for('index'))

    product = getrecord("products", product_id=product_id)
    if len(product) > 0 and product[0]['image']:
        file_path = os.path.join("static", product[0]['image'])
        if os.path.exists(file_path):
            os.remove(file_path)

    if deleterecord("products", product_id=product_id):
        flash("Product deleted successfully!")
    else:
        flash("Failed to delete product.")
    return redirect(url_for('inventory'))

@app.route("/sales")
def sales_history() -> None:
    if 'email' not in session:
        return redirect(url_for('index'))
    data = get_sales_history()
    return render_template("sales.html", **data)

if __name__ == '__main__':
    app.run(debug=True)
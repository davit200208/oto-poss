import sqlite3
import os
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.utils import secure_filename
from functools import wraps

app = Flask(__name__)
# სესიების დასაცავად
app.secret_key = os.environ.get('SECRET_KEY', 'oto_super_secure_secret_key_2026_brand')
DATABASE = 'shop_database.db'

# ადმინის პაროლი (Default: OtoStore2026!)
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'OtoStore2026!')

UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'gif'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# დეკორატორი ადმინის გვერდების დასაცავად
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('is_admin'):
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function

def init_db():
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            price REAL NOT NULL,
            description TEXT,
            image_url TEXT,
            sizes TEXT,
            stock INTEGER DEFAULT 0,
            barcode TEXT UNIQUE
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            address TEXT NOT NULL,
            personal_id TEXT NOT NULL,
            items_details TEXT NOT NULL,
            total_price REAL NOT NULL,
            payment_status TEXT DEFAULT 'PENDING',
            order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            id INTEGER PRIMARY KEY,
            hero_title TEXT,
            hero_subtitle TEXT,
            hero_bg_image TEXT
        )
    ''')
    
    cursor.execute("SELECT COUNT(*) FROM settings")
    if cursor.fetchone()[0] == 0:
        cursor.execute('''
            INSERT INTO settings (id, hero_title, hero_subtitle, hero_bg_image)
            VALUES (1, 'ØTO STORE', 'ახალი გაზაფხული-ზაფხულის კოლექცია', 'default_hero.jpg')
        ''')
    
    conn.commit()
    conn.close()

init_db()

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

# --- კლიენტის გვერდები ---

@app.route('/')
def index():
    conn = get_db_connection()
    products = conn.execute('SELECT * FROM products').fetchall()
    site_settings = conn.execute('SELECT * FROM settings WHERE id = 1').fetchone()
    conn.close()
    return render_template('index.html', products=products, settings=site_settings)

@app.route('/product/<int:product_id>', methods=['GET', 'POST'])
def product_detail(product_id):
    conn = get_db_connection()
    product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    conn.close()
    if product is None: return "პროდუქტი ვერ მოიძებნა", 404

    if request.method == 'POST':
        selected_size = request.form.get('selected_size')
        if 'cart' not in session: session['cart'] = []
        cart = session['cart']
        
        item_exists = False
        for item in cart:
            if item['id'] == product_id and item['size'] == selected_size:
                item['quantity'] += 1
                item_exists = True
                break
        if not item_exists:
            cart.append({'id': product['id'], 'title': product['title'], 'price': product['price'], 'size': selected_size, 'quantity': 1})
            
        session['cart'] = cart
        return redirect(url_for('cart_page'))
    return render_template('product.html', product=product)

@app.route('/cart')
def cart_page():
    cart = session.get('cart', [])
    total_price = sum(item['price'] * item['quantity'] for item in cart)
    return render_template('cart.html', cart=cart, total_price=total_price)

@app.route('/cart/clear')
def clear_cart():
    session.pop('cart', None)
    return redirect(url_for('cart_page'))

@app.route('/checkout', methods=['POST'])
def checkout():
    cart = session.get('cart', [])
    if not cart: return redirect(url_for('index'))
        
    first_name = request.form.get('first_name')
    last_name = request.form.get('last_name')
    phone = request.form.get('phone')
    address = request.form.get('address')
    personal_id = request.form.get('personal_id')
    total_price = sum(item['price'] * item['quantity'] for item in cart)
    items_details = ", ".join([f"{item['title']} ({item['size']}) x {item['quantity']}" for item in cart])
    
    conn = get_db_connection()
    conn.execute('''
        INSERT INTO orders (first_name, last_name, phone, address, personal_id, items_details, total_price, payment_status)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'PAID')
    ''', (first_name, last_name, phone, address, personal_id, items_details, total_price))
    
    for item in cart:
        conn.execute('UPDATE products SET stock = MAX(0, stock - ?) WHERE id = ?', (item['quantity'], item['id']))
        
    conn.commit()
    conn.close()
    session.pop('cart', None)
    return render_template('success.html', total_price=total_price)


# --- ავტორიზაციის მარშრუტები ---

@app.route('/login', methods=['GET', 'POST'])
def admin_login():
    if session.get('is_admin'):
        return redirect(url_for('admin_dashboard'))
        
    if request.method == 'POST':
        password = request.form.get('password')
        if password == ADMIN_PASSWORD:
            session['is_admin'] = True
            return redirect(url_for('admin_dashboard'))
        else:
            flash('არასწორი პაროლი! სცადეთ თავიდან.', 'danger')
            
    return render_template('login.html')

@app.route('/logout')
def admin_logout():
    session.pop('is_admin', None)
    return redirect(url_for('index'))


# --- მართვის პანელი (დაცული გვერდები) ---

@app.route('/admin')
@login_required
def admin_dashboard():
    conn = get_db_connection()
    products = conn.execute('SELECT * FROM products').fetchall()
    orders = conn.execute('SELECT * FROM orders ORDER BY order_date DESC').fetchall()
    site_settings = conn.execute('SELECT * FROM settings WHERE id = 1').fetchone()
    conn.close()
    return render_template('admin.html', products=products, orders=orders, settings=site_settings)

@app.route('/admin/settings', methods=['POST'])
@login_required
def admin_update_settings():
    hero_title = request.form['hero_title']
    hero_subtitle = request.form['hero_subtitle']
    file = request.files.get('hero_bg_file')
    
    conn = get_db_connection()
    current_settings = conn.execute('SELECT hero_bg_image FROM settings WHERE id = 1').fetchone()
    filename = current_settings['hero_bg_image'] if current_settings else 'default_hero.jpg'
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        
    conn.execute('''
        UPDATE settings 
        SET hero_title = ?, hero_subtitle = ?, hero_bg_image = ?
        WHERE id = 1
    ''', (hero_title, hero_subtitle, filename))
    conn.commit()
    conn.close()
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/add', methods=['GET', 'POST'])
@login_required
def admin_add_product():
    if request.method == 'POST':
        title = request.form['title']
        price = float(request.form['price'])
        description = request.form['description']
        sizes = request.form['sizes']
        stock = int(request.form['stock'])
        barcode = request.form['barcode']
        
        file = request.files.get('image_file')
        filename = 'default.jpg'
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        
        conn = get_db_connection()
        try:
            conn.execute('INSERT INTO products (title, price, description, image_url, sizes, stock, barcode) VALUES (?, ?, ?, ?, ?, ?, ?)',
                         (title, price, description, filename, sizes, stock, barcode))
            conn.commit()
        except sqlite3.IntegrityError:
            return "შეცდომა: ეს შტრიხკოდი უკვე გამოყენებულია!", 400
        finally:
            conn.close()
        return redirect(url_for('admin_dashboard'))
    return render_template('admin_add.html')

@app.route('/admin/order/delete/<int:order_id>', methods=['POST'])
@login_required
def admin_delete_order(order_id):
    conn = get_db_connection()
    conn.execute('DELETE FROM orders WHERE id = ?', (order_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/order/edit/<int:order_id>', methods=['GET', 'POST'])
@login_required
def admin_edit_order(order_id):
    conn = get_db_connection()
    order = conn.execute('SELECT * FROM orders WHERE id = ?', (order_id,)).fetchone()
    if request.method == 'POST':
        conn.execute('''
            UPDATE orders SET first_name=?, last_name=?, phone=?, address=?, personal_id=?, payment_status=?
            WHERE id=?
        ''', (request.form['first_name'], request.form['last_name'], request.form['phone'], request.form['address'], request.form['personal_id'], request.form['payment_status'], order_id))
        conn.commit()
        conn.close()
        return redirect(url_for('admin_dashboard'))
    conn.close()
    return render_template('admin_edit_order.html', order=order)

@app.route('/admin/order/print/<int:order_id>')
@login_required
def admin_print_receipt(order_id):
    conn = get_db_connection()
    order = conn.execute('SELECT * FROM orders WHERE id = ?', (order_id,)).fetchone()
    conn.close()
    return render_template('receipt.html', order=order)

@app.route('/admin/delete/<int:product_id>', methods=['POST'])
@login_required
def admin_delete_product(product_id):
    conn = get_db_connection()
    conn.execute('DELETE FROM products WHERE id = ?', (product_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('admin_dashboard'))

if __name__ == '__main__':
    app.run(debug=True)
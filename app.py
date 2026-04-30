from flask import Flask, render_template, redirect, url_for, flash, request, jsonify
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from config import Config
from extensions import db

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = '请先登录以访问此页面'

from models import User, Errand, Order, Progress, Payment, Complaint, Review

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        user_type = request.form.get('user_type')
        
        if User.query.filter_by(username=username).first():
            flash('用户名已存在', 'danger')
            return redirect(url_for('register'))
        
        if User.query.filter_by(email=email).first():
            flash('邮箱已被注册', 'danger')
            return redirect(url_for('register'))
        
        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password),
            user_type=user_type
        )
        db.session.add(user)
        db.session.commit()
        
        flash('注册成功！请登录', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = User.query.filter_by(username=username).first()
        
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            next_page = request.args.get('next')
            return redirect(next_page if next_page else url_for('index'))
        else:
            flash('用户名或密码错误', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html')

@app.route('/errands')
@login_required
def errands():
    errands = Errand.query.filter_by(status='open').order_by(Errand.created_at.desc()).all()
    return render_template('errands.html', errands=errands)

@app.route('/errand/create', methods=['GET', 'POST'])
@login_required
def create_errand():
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        category = request.form.get('category')
        reward = float(request.form.get('reward'))
        pickup_location = request.form.get('pickup_location')
        delivery_location = request.form.get('delivery_location')
        deadline = datetime.strptime(request.form.get('deadline'), '%Y-%m-%dT%H:%M')
        
        errand = Errand(
            title=title,
            description=description,
            category=category,
            reward=reward,
            pickup_location=pickup_location,
            delivery_location=delivery_location,
            deadline=deadline,
            publisher_id=current_user.id
        )
        db.session.add(errand)
        db.session.commit()
        
        flash('跑腿任务发布成功！', 'success')
        return redirect(url_for('errands'))
    
    return render_template('create_errand.html')

@app.route('/errand/<int:errand_id>')
@login_required
def errand_detail(errand_id):
    errand = Errand.query.get_or_404(errand_id)
    return render_template('errand_detail.html', errand=errand)

@app.route('/errand/<int:errand_id>/accept', methods=['POST'])
@login_required
def accept_errand(errand_id):
    errand = Errand.query.get_or_404(errand_id)
    
    if errand.status != 'open':
        flash('该任务已被接单或已完成', 'danger')
        return redirect(url_for('errand_detail', errand_id=errand_id))
    
    if errand.publisher_id == current_user.id:
        flash('不能接自己发布的任务', 'danger')
        return redirect(url_for('errand_detail', errand_id=errand_id))
    
    errand.status = 'accepted'
    errand.runner_id = current_user.id
    
    order = Order(
        errand_id=errand_id,
        publisher_id=errand.publisher_id,
        runner_id=current_user.id
    )
    
    progress = Progress(
        order_id=order.id,
        status='accepted',
        description='任务已被接单'
    )
    
    db.session.add(order)
    db.session.add(progress)
    db.session.commit()
    
    flash('接单成功！', 'success')
    return redirect(url_for('my_orders'))

@app.route('/my_orders')
@login_required
def my_orders():
    published_orders = Order.query.filter_by(publisher_id=current_user.id).all()
    accepted_orders = Order.query.filter_by(runner_id=current_user.id).all()
    return render_template('my_orders.html', published_orders=published_orders, accepted_orders=accepted_orders)

@app.route('/order/<int:order_id>')
@login_required
def order_detail(order_id):
    order = Order.query.get_or_404(order_id)
    progresses = Progress.query.filter_by(order_id=order_id).order_by(Progress.created_at.asc()).all()
    return render_template('order_detail.html', order=order, progresses=progresses)

@app.route('/order/<int:order_id>/update_progress', methods=['POST'])
@login_required
def update_progress(order_id):
    order = Order.query.get_or_404(order_id)
    
    if order.runner_id != current_user.id:
        flash('只有接单者可以更新进度', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    
    status = request.form.get('status')
    description = request.form.get('description')
    
    progress = Progress(
        order_id=order_id,
        status=status,
        description=description
    )
    
    db.session.add(progress)
    
    if status == 'completed':
        order.status = 'completed'
        order.errand.status = 'completed'
    
    db.session.commit()
    
    flash('进度更新成功！', 'success')
    return redirect(url_for('order_detail', order_id=order_id))

@app.route('/order/<int:order_id>/confirm', methods=['POST'])
@login_required
def confirm_order(order_id):
    order = Order.query.get_or_404(order_id)
    
    if order.publisher_id != current_user.id:
        flash('只有发布者可以确认完成', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    
    if order.status != 'completed':
        flash('任务尚未标记为完成', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    
    order.status = 'confirmed'
    order.completed_at = datetime.utcnow()
    
    payment = Payment(
        order_id=order_id,
        amount=order.errand.reward,
        status='pending'
    )
    
    db.session.add(payment)
    db.session.commit()
    
    flash('任务已确认完成！请进行费用结算', 'success')
    return redirect(url_for('payment', order_id=order_id))

@app.route('/order/<int:order_id>/payment', methods=['GET', 'POST'])
@login_required
def payment(order_id):
    order = Order.query.get_or_404(order_id)
    payment = Payment.query.filter_by(order_id=order_id).first()
    
    if request.method == 'POST':
        if order.publisher_id != current_user.id:
            flash('只有发布者可以进行支付', 'danger')
            return redirect(url_for('order_detail', order_id=order_id))
        
        payment_method = request.form.get('payment_method')
        payment.status = 'completed'
        payment.payment_method = payment_method
        payment.paid_at = datetime.utcnow()
        
        order.status = 'paid'
        
        db.session.commit()
        
        flash('支付成功！', 'success')
        return redirect(url_for('review_order', order_id=order_id))
    
    return render_template('payment.html', order=order, payment=payment)

@app.route('/order/<int:order_id>/review', methods=['GET', 'POST'])
@login_required
def review_order(order_id):
    order = Order.query.get_or_404(order_id)
    existing_review = Review.query.filter_by(order_id=order_id, reviewer_id=current_user.id).first()
    
    if request.method == 'POST':
        if existing_review:
            flash('您已评价过此订单', 'danger')
            return redirect(url_for('order_detail', order_id=order_id))
        
        rating = int(request.form.get('rating'))
        comment = request.form.get('comment')
        
        review = Review(
            order_id=order_id,
            reviewer_id=current_user.id,
            reviewee_id=order.runner_id if current_user.id == order.publisher_id else order.publisher_id,
            rating=rating,
            comment=comment
        )
        
        db.session.add(review)
        
        reviewee = User.query.get(review.reviewee_id)
        if reviewee.review_count is None:
            reviewee.review_count = 0
        if reviewee.average_rating is None:
            reviewee.average_rating = 0.0
        
        total_rating = reviewee.average_rating * reviewee.review_count + rating
        reviewee.review_count += 1
        reviewee.average_rating = total_rating / reviewee.review_count
        
        db.session.commit()
        
        flash('评价成功！', 'success')
        return redirect(url_for('order_detail', order_id=order_id))
    
    return render_template('review.html', order=order, existing_review=existing_review)

@app.route('/order/<int:order_id>/complaint', methods=['GET', 'POST'])
@login_required
def complaint_order(order_id):
    order = Order.query.get_or_404(order_id)
    existing_complaint = Complaint.query.filter_by(order_id=order_id).first()
    
    if request.method == 'POST':
        if existing_complaint:
            flash('此订单已有投诉', 'danger')
            return redirect(url_for('order_detail', order_id=order_id))
        
        title = request.form.get('title')
        description = request.form.get('description')
        complaint_type = request.form.get('complaint_type')
        
        complaint = Complaint(
            order_id=order_id,
            complainant_id=current_user.id,
            title=title,
            description=description,
            complaint_type=complaint_type
        )
        
        db.session.add(complaint)
        db.session.commit()
        
        flash('投诉已提交，我们会尽快处理', 'success')
        return redirect(url_for('order_detail', order_id=order_id))
    
    return render_template('complaint.html', order=order, existing_complaint=existing_complaint)

@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html', user=current_user)

@app.route('/profile/edit', methods=['GET', 'POST'])
@login_required
def edit_profile():
    if request.method == 'POST':
        current_user.real_name = request.form.get('real_name')
        current_user.phone = request.form.get('phone')
        current_user.address = request.form.get('address')
        
        db.session.commit()
        flash('个人信息更新成功！', 'success')
        return redirect(url_for('profile'))
    
    return render_template('edit_profile.html', user=current_user)

def create_tables():
    with app.app_context():
        db.create_all()

if __name__ == '__main__':
    create_tables()
    app.run(debug=True)

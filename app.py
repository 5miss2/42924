from flask import Flask, render_template, redirect, url_for, flash, request
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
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
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        user_type = request.form.get('user_type', 'user')
        
        if not username or not email or not password:
            flash('请填写所有必填项', 'danger')
            return redirect(url_for('register'))
        
        if len(username) < 3 or len(username) > 20:
            flash('用户名长度应在3-20个字符之间', 'danger')
            return redirect(url_for('register'))
        
        if len(password) < 6:
            flash('密码长度至少为6个字符', 'danger')
            return redirect(url_for('register'))
        
        if User.query.filter_by(username=username).first():
            flash('用户名已存在', 'danger')
            return redirect(url_for('register'))
        
        if User.query.filter_by(email=email).first():
            flash('邮箱已被注册', 'danger')
            return redirect(url_for('register'))
        
        try:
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
        except Exception as e:
            db.session.rollback()
            app.logger.error(f'注册失败: {str(e)}')
            flash('注册失败，请稍后重试', 'danger')
            return redirect(url_for('register'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        if not username or not password:
            flash('请填写用户名和密码', 'danger')
            return redirect(url_for('login'))
        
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
        try:
            title = request.form.get('title', '').strip()
            description = request.form.get('description', '').strip()
            category = request.form.get('category', '')
            reward_str = request.form.get('reward', '')
            pickup_location = request.form.get('pickup_location', '').strip()
            delivery_location = request.form.get('delivery_location', '').strip()
            deadline_str = request.form.get('deadline', '')
            
            if not all([title, description, category, reward_str, pickup_location, delivery_location, deadline_str]):
                flash('请填写所有必填项', 'danger')
                return redirect(url_for('create_errand'))
            
            try:
                reward = float(reward_str)
                if reward <= 0:
                    raise ValueError('奖励金额必须大于0')
            except ValueError:
                flash('请输入有效的奖励金额（必须大于0）', 'danger')
                return redirect(url_for('create_errand'))
            
            try:
                deadline = datetime.strptime(deadline_str, '%Y-%m-%dT%H:%M')
                if deadline <= datetime.now():
                    flash('截止时间必须是未来的时间', 'danger')
                    return redirect(url_for('create_errand'))
            except ValueError:
                flash('请输入有效的截止时间', 'danger')
                return redirect(url_for('create_errand'))
            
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
        except Exception as e:
            db.session.rollback()
            app.logger.error(f'发布任务失败: {str(e)}')
            flash('发布任务失败，请稍后重试', 'danger')
            return redirect(url_for('create_errand'))
    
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
    
    try:
        errand.status = 'accepted'
        errand.runner_id = current_user.id
        
        order = Order(
            errand_id=errand_id,
            publisher_id=errand.publisher_id,
            runner_id=current_user.id
        )
        db.session.add(order)
        db.session.flush()
        
        progress = Progress(
            order_id=order.id,
            status='accepted',
            description='任务已被接单'
        )
        db.session.add(progress)
        db.session.commit()
        
        flash('接单成功！', 'success')
        return redirect(url_for('my_orders'))
    except Exception as e:
        db.session.rollback()
        app.logger.error(f'接单失败: {str(e)}')
        flash('接单失败，请稍后重试', 'danger')
        return redirect(url_for('errand_detail', errand_id=errand_id))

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
    
    try:
        status = request.form.get('status', '')
        description = request.form.get('description', '').strip()
        
        valid_statuses = ['picked_up', 'on_way', 'delivered', 'completed']
        if status not in valid_statuses:
            flash('无效的进度状态', 'danger')
            return redirect(url_for('order_detail', order_id=order_id))
        
        progress = Progress(
            order_id=order_id,
            status=status,
            description=description
        )
        db.session.add(progress)
        
        if status == 'completed':
            order.status = 'completed'
            errand = Errand.query.get(order.errand_id)
            if errand:
                errand.status = 'completed'
        
        db.session.commit()
        flash('进度更新成功！', 'success')
    except Exception as e:
        db.session.rollback()
        app.logger.error(f'更新进度失败: {str(e)}')
        flash('更新进度失败，请稍后重试', 'danger')
    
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
    
    try:
        order.status = 'confirmed'
        order.completed_at = datetime.utcnow()
        
        errand = Errand.query.get(order.errand_id)
        payment = Payment(
            order_id=order_id,
            amount=errand.reward if errand else 0,
            status='pending'
        )
        db.session.add(payment)
        db.session.commit()
        
        flash('任务已确认完成！请进行费用结算', 'success')
        return redirect(url_for('payment', order_id=order_id))
    except Exception as e:
        db.session.rollback()
        app.logger.error(f'确认订单失败: {str(e)}')
        flash('确认订单失败，请稍后重试', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))

@app.route('/order/<int:order_id>/payment', methods=['GET', 'POST'])
@login_required
def payment(order_id):
    order = Order.query.get_or_404(order_id)
    payment = Payment.query.filter_by(order_id=order_id).first()
    
    if not payment:
        flash('支付记录不存在', 'danger')
        return redirect(url_for('order_detail', order_id=order_id))
    
    if request.method == 'POST':
        if order.publisher_id != current_user.id:
            flash('只有发布者可以进行支付', 'danger')
            return redirect(url_for('order_detail', order_id=order_id))
        
        try:
            payment_method = request.form.get('payment_method', '')
            valid_methods = ['alipay', 'wechat', 'balance']
            
            if payment_method not in valid_methods:
                flash('请选择有效的支付方式', 'danger')
                return redirect(url_for('payment', order_id=order_id))
            
            payment.status = 'completed'
            payment.payment_method = payment_method
            payment.paid_at = datetime.utcnow()
            order.status = 'paid'
            
            db.session.commit()
            flash('支付成功！', 'success')
            return redirect(url_for('review_order', order_id=order_id))
        except Exception as e:
            db.session.rollback()
            app.logger.error(f'支付失败: {str(e)}')
            flash('支付失败，请稍后重试', 'danger')
            return redirect(url_for('payment', order_id=order_id))
    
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
        
        if order.status not in ['confirmed', 'paid']:
            flash('只有已确认或已支付的订单才能评价', 'danger')
            return redirect(url_for('order_detail', order_id=order_id))
        
        try:
            rating_str = request.form.get('rating', '5')
            rating = int(rating_str)
            
            if rating < 1 or rating > 5:
                flash('评分必须在1-5之间', 'danger')
                return redirect(url_for('review_order', order_id=order_id))
            
            comment = request.form.get('comment', '').strip()
            
            reviewee_id = order.runner_id if current_user.id == order.publisher_id else order.publisher_id
            
            review = Review(
                order_id=order_id,
                reviewer_id=current_user.id,
                reviewee_id=reviewee_id,
                rating=rating,
                comment=comment
            )
            db.session.add(review)
            
            reviewee = User.query.get(reviewee_id)
            if reviewee:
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
        except ValueError:
            flash('请输入有效的评分', 'danger')
            return redirect(url_for('review_order', order_id=order_id))
        except Exception as e:
            db.session.rollback()
            app.logger.error(f'评价失败: {str(e)}')
            flash('评价失败，请稍后重试', 'danger')
            return redirect(url_for('review_order', order_id=order_id))
    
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
        
        try:
            title = request.form.get('title', '').strip()
            description = request.form.get('description', '').strip()
            complaint_type = request.form.get('complaint_type', '')
            
            if not all([title, description, complaint_type]):
                flash('请填写所有必填项', 'danger')
                return redirect(url_for('complaint_order', order_id=order_id))
            
            valid_types = ['服务态度', '超时', '物品损坏', '其他']
            if complaint_type not in valid_types:
                flash('请选择有效的投诉类型', 'danger')
                return redirect(url_for('complaint_order', order_id=order_id))
            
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
        except Exception as e:
            db.session.rollback()
            app.logger.error(f'投诉失败: {str(e)}')
            flash('投诉失败，请稍后重试', 'danger')
            return redirect(url_for('complaint_order', order_id=order_id))
    
    return render_template('complaint.html', order=order, existing_complaint=existing_complaint)

@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html', user=current_user)

@app.route('/profile/edit', methods=['GET', 'POST'])
@login_required
def edit_profile():
    if request.method == 'POST':
        try:
            real_name = request.form.get('real_name', '').strip()
            phone = request.form.get('phone', '').strip()
            address = request.form.get('address', '').strip()
            
            current_user.real_name = real_name if real_name else None
            current_user.phone = phone if phone else None
            current_user.address = address if address else None
            
            db.session.commit()
            flash('个人信息更新成功！', 'success')
            return redirect(url_for('profile'))
        except Exception as e:
            db.session.rollback()
            app.logger.error(f'更新个人信息失败: {str(e)}')
            flash('更新个人信息失败，请稍后重试', 'danger')
            return redirect(url_for('edit_profile'))
    
    return render_template('edit_profile.html', user=current_user)

def create_tables():
    with app.app_context():
        db.create_all()

if __name__ == '__main__':
    create_tables()
    app.run(debug=True)

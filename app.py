import os
from flask import Flask, render_template, redirect, url_for, flash, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, date, timedelta
import stripe
from config import Config
from functools import wraps

# ============================================================================
# INICIALIZAÇÃO DO FLASK
# ============================================================================
app = Flask(__name__)
app.config.from_object(Config)

# Inicialização do banco de dados
db = SQLAlchemy(app)

# Inicialização do Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Inicialização do Stripe
stripe.api_key = app.config['STRIPE_SECRET_KEY']

# ============================================================================
# MODELOS DO BANCO DE DADOS
# ============================================================================

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    age = db.Column(db.Integer, nullable=False)
    gender = db.Column(db.String(20), nullable=False)
    seeking = db.Column(db.String(20), nullable=False)
    bio = db.Column(db.Text)
    city = db.Column(db.String(100))
    profile_picture = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)
    is_admin = db.Column(db.Boolean, default=False)
    
    # Relacionamentos
    photos = db.relationship('Photo', backref='user', lazy=True)
    subscription = db.relationship('Subscription', backref='user', uselist=False, lazy=True)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    @property
    def is_premium(self):
        if self.subscription:
            return self.subscription.is_active and self.subscription.end_date > datetime.utcnow()
        return False

class Photo(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(200), nullable=False)
    is_main = db.Column(db.Boolean, default=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

class Subscription(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    stripe_customer_id = db.Column(db.String(100))
    stripe_subscription_id = db.Column(db.String(100))
    plan_type = db.Column(db.String(50), default='monthly')
    start_date = db.Column(db.DateTime, default=datetime.utcnow)
    end_date = db.Column(db.DateTime)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Match(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user1_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    user2_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    matched_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)

class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    sent_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_read = db.Column(db.Boolean, default=False)

# ============================================================================
# FUNÇÕES AUXILIARES
# ============================================================================

# Função para carregar usuário
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Decorador para admin
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_admin:
            flash('Acesso restrito a administradores.')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

# Funções auxiliares
def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

# ============================================================================
# ROTAS DA APLICAÇÃO
# ============================================================================

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        user = User.query.filter_by(email=email).first()
        
        if user and user.check_password(password):
            if user.is_active:
                login_user(user, remember=True)
                next_page = request.args.get('next')
                return redirect(next_page or url_for('dashboard'))
            else:
                flash('Conta desativada. Entre em contato com o suporte.')
        else:
            flash('Email ou senha incorretos.')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        email = request.form.get('email')
        name = request.form.get('name')
        age = request.form.get('age')
        gender = request.form.get('gender')
        seeking = request.form.get('seeking')
        city = request.form.get('city')
        bio = request.form.get('bio')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        if password != confirm_password:
            flash('As senhas não coincidem.')
            return redirect(url_for('register'))
        
        if User.query.filter_by(email=email).first():
            flash('Email já cadastrado.')
            return redirect(url_for('register'))
        
        user = User(
            email=email,
            name=name,
            age=age,
            gender=gender,
            seeking=seeking,
            city=city,
            bio=bio
        )
        user.set_password(password)
        
        db.session.add(user)
        db.session.commit()
        
        flash('Cadastro realizado com sucesso! Faça login para continuar.')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    # Buscar usuários compatíveis
    compatible_users = User.query.filter(
        User.id != current_user.id,
        User.is_active == True,
        User.gender == current_user.seeking,
        User.seeking == current_user.gender
    ).limit(20).all()
    
    return render_template('dashboard.html', 
                         user=current_user, 
                         compatible_users=compatible_users,
                         monthly_price=app.config['MONTHLY_PRICE'])

@app.route('/profiles')
@login_required
def profiles():
  
    class MockUser:
        def __init__(self, id, name, age, city, occupation, bio):
            self.id = id
            self.name = name
            self.age = age
            self.city = city
            self.occupation = occupation
            self.bio = bio
            self.gender = 'Feminino' if id % 2 == 1 else 'Masculino'
            self.seeking = 'Masculino' if id % 2 == 1 else 'Feminino'
            self.is_active = True
    
    users_list = [
        MockUser(1, 'Ana Silva', 28, 'São Paulo', 'Designer', 'Amo arte e viagens!'),
        MockUser(2, 'Carlos Oliveira', 32, 'Rio de Janeiro', 'Engenheiro', 'Gosto de esportes e música.'),
        MockUser(3, 'Mariana Santos', 25, 'Belo Horizonte', 'Médica', 'Apaixonada por animais.'),
        MockUser(4, 'Pedro Costa', 30, 'Curitiba', 'Professor', 'Adoro livros e café.'),
        MockUser(5, 'Julia Ferreira', 27, 'Porto Alegre', 'Advogada', 'Viajante e fotógrafa.'),
        MockUser(6, 'Rafael Lima', 35, 'Brasília', 'Arquiteto', 'Amo natureza e arquitetura.'),
        MockUser(7, 'Fernanda Costa', 29, 'Salvador', 'Psicóloga', 'Gosto de ajudar pessoas.'),
        MockUser(8, 'Bruno Santos', 31, 'Fortaleza', 'Chef', 'Apaixonado por gastronomia.'),
    ]
    
    # Simular objeto de paginação que o template espera
    class MockPagination:
        def __init__(self):
            self.items = users_list
            self.page = 1
            self.per_page = 12
            self.total = len(users_list)
            self.pages = 1
            self.has_next = False
            self.has_prev = False
        
        def iter_pages(self, left_edge=2, left_current=2, right_current=5, right_edge=2):
            return [1]
    
    users = MockPagination()
    
    return render_template('profiles.html', users=users)

@app.route('/profile/<int:user_id>')
@login_required
def view_profile(user_id):
    user = User.query.get_or_404(user_id)
    photos = Photo.query.filter_by(user_id=user_id).all()
    return render_template('profile.html', user=user, photos=photos)

@app.route('/my-profile', methods=['GET', 'POST'])
@login_required
def my_profile():
    if request.method == 'POST':
        current_user.name = request.form.get('name')
        current_user.age = request.form.get('age')
        current_user.bio = request.form.get('bio')
        current_user.city = request.form.get('city')
        
        db.session.commit()
        flash('Perfil atualizado com sucesso!')
        return redirect(url_for('my_profile'))
    
    photos = Photo.query.filter_by(user_id=current_user.id).all()
    return render_template('my_profile.html', photos=photos)

@app.route('/upload-photo', methods=['POST'])
@login_required
def upload_photo():
    if 'photo' not in request.files:
        flash('Nenhum arquivo selecionado.')
        return redirect(url_for('my_profile'))
    
    file = request.files['photo']
    
    if file.filename == '':
        flash('Nenhum arquivo selecionado.')
        return redirect(url_for('my_profile'))
    
    if file and allowed_file(file.filename):
        filename = secure_filename(f"{current_user.id}_{datetime.now().strftime('%Y%m%d%H%M%S')}_{file.filename}")
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        
        # Criar pasta se não existir
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        file.save(filepath)
        
        # Verificar se é a primeira foto (torná-la principal)
        photos_count = Photo.query.filter_by(user_id=current_user.id).count()
        is_main = photos_count == 0
        
        photo = Photo(
            filename=filename,
            is_main=is_main,
            user_id=current_user.id
        )
        
        db.session.add(photo)
        db.session.commit()
        
        flash('Foto enviada com sucesso!')
    else:
        flash('Formato de arquivo não permitido. Use JPG, PNG ou GIF.')
    
    return redirect(url_for('my_profile'))

@app.route('/set-main-photo/<int:photo_id>')
@login_required
def set_main_photo(photo_id):
    photo = Photo.query.get_or_404(photo_id)
    
    if photo.user_id != current_user.id:
        flash('Acesso não autorizado.')
        return redirect(url_for('my_profile'))
    
    # Remover principal de todas as fotos do usuário
    Photo.query.filter_by(user_id=current_user.id).update({'is_main': False})
    
    # Definir nova foto principal
    photo.is_main = True
    db.session.commit()
    
    flash('Foto principal atualizada!')
    return redirect(url_for('my_profile'))

@app.route('/payment')
@login_required
def payment():
    return render_template('payment.html', 
                         monthly_price=app.config['MONTHLY_PRICE'],
                         stripe_public_key=app.config['STRIPE_PUBLIC_KEY'])

@app.route('/create-checkout-session', methods=['POST'])
@login_required
def create_checkout_session():
    try:
        checkout_session = stripe.checkout.Session.create(
            payment_method_types=['card'],
            line_items=[{
                'price_data': {
                    'currency': 'brl',
                    'product_data': {
                        'name': 'Assinatura Mensal - CupidConnect',
                    },
                    'unit_amount': int(app.config['MONTHLY_PRICE'] * 100),
                },
                'quantity': 1,
            }],
            mode='subscription',
            success_url=url_for('payment_success', _external=True) + '?session_id={CHECKOUT_SESSION_ID}',
            cancel_url=url_for('payment', _external=True),
            customer_email=current_user.email,
            metadata={
                'user_id': current_user.id
            }
        )
        return jsonify({'id': checkout_session.id})
    except Exception as e:
        return jsonify(error=str(e)), 400

@app.route('/payment-success')
@login_required
def payment_success():
    session_id = request.args.get('session_id')
    
    try:
        # Recuperar sessão do Stripe
        session = stripe.checkout.Session.retrieve(session_id)
        
        if session.payment_status == 'paid':
            # Atualizar assinatura do usuário
            subscription = Subscription.query.filter_by(user_id=current_user.id).first()
            
            if not subscription:
                subscription = Subscription(user_id=current_user.id)
            
            subscription.stripe_customer_id = session.customer
            subscription.stripe_subscription_id = session.subscription
            subscription.is_active = True
            subscription.start_date = datetime.utcnow()
            subscription.end_date = datetime.utcnow().replace(day=28) + timedelta(days=30)
            
            if not subscription.id:
                db.session.add(subscription)
            
            db.session.commit()
            
            flash('Pagamento realizado com sucesso! Sua assinatura está ativa.')
            return redirect(url_for('dashboard'))
    
    except Exception as e:
        flash(f'Erro ao processar pagamento: {str(e)}')
    
    return redirect(url_for('dashboard'))

@app.route('/cancel-subscription')
@login_required
def cancel_subscription():
    subscription = Subscription.query.filter_by(user_id=current_user.id).first()
    
    if subscription and subscription.is_active:
        try:
            stripe.Subscription.delete(subscription.stripe_subscription_id)
            subscription.is_active = False
            db.session.commit()
            flash('Assinatura cancelada com sucesso.')
        except Exception as e:
            flash(f'Erro ao cancelar assinatura: {str(e)}')
    
    return redirect(url_for('dashboard'))

@app.route('/admin')
@login_required
@admin_required
def admin_panel():
    total_users = User.query.count()
    total_premium = Subscription.query.filter_by(is_active=True).count()
    total_revenue = Subscription.query.filter_by(is_active=True).count() * app.config['MONTHLY_PRICE']
    
    recent_users = User.query.order_by(User.created_at.desc()).limit(10).all()
    
    return render_template('admin.html',
                         total_users=total_users,
                         total_premium=total_premium,
                         total_revenue=total_revenue,
                         recent_users=recent_users)

@app.route('/webhook', methods=['POST'])
def stripe_webhook():
    payload = request.get_data(as_text=True)
    sig_header = request.headers.get('Stripe-Signature')
    
    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, os.environ.get('STRIPE_WEBHOOK_SECRET', '')
        )
    except ValueError as e:
        return 'Invalid payload', 400
    except stripe.error.SignatureVerificationError as e:
        return 'Invalid signature', 400
    
    # Processar eventos do Stripe
    if event['type'] == 'customer.subscription.deleted':
        subscription_data = event['data']['object']
        subscription = Subscription.query.filter_by(
            stripe_subscription_id=subscription_data['id']
        ).first()
        
        if subscription:
            subscription.is_active = False
            db.session.commit()
    
    return jsonify({'status': 'success'})

# ============================================================================
# INICIALIZAÇÃO DO BANCO DE DADOS
# ============================================================================

with app.app_context():
    db.create_all()
    
    # Criar pasta de uploads se não existir
    if not os.path.exists(app.config['UPLOAD_FOLDER']):
        os.makedirs(app.config['UPLOAD_FOLDER'])
    
    # Criar usuário admin se não existir
    admin = User.query.filter_by(email='admin@cupidconnect.com').first()
    if not admin:
        admin = User(
            email='admin@cupidconnect.com',
            name='Administrador',
            age=30,
            gender='male',
            seeking='female',
            city='São Paulo',
            bio='Administrador do sistema',
            is_admin=True
        )
        admin.set_password('admin123')
        db.session.add(admin)
        db.session.commit()
        print('=' * 50)
        print('USUÁRIO ADMIN CRIADO:')
        print('Email: admin@cupidconnect.com')
        print('Senha: admin123')
        print('=' * 50)
# ============================================================================
# EXECUÇÃO PRINCIPAL
# ============================================================================

if __name__ == '__main__':
    app.run(debug=True, port=5000)
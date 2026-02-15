from flask import Blueprint, render_template, redirect, url_for, flash, request, abort, current_app
from flask_login import login_user, logout_user, login_required, current_user
from sqlalchemy import or_
from datetime import datetime
from werkzeug.utils import secure_filename
import os

from . import forms
from .models import User, db, Article, Category
from .forms import RegistrationForm, LoginForm, ArticleForm, SearchForm
from app.forms import ArticleForm

main_bp = Blueprint('main', __name__)

# ----------------------
# Home route — show latest 12 published articles
# ----------------------
@main_bp.route('/')
@login_required  # or keep public — your choice
def home():
    # Get one recent from each major category + extras
    categories = Category.query.all()
    featured = []
    
    for cat in categories[:8]:  # limit to 8 categories
        art = Article.query.filter_by(category_id=cat.id, is_published=True)\
                           .order_by(Article.created_at.desc())\
                           .first()
        if art:
            featured.append(art)
    
    # Add more recent ones to reach 8-12
    extra = Article.query.filter_by(is_published=True)\
                         .order_by(Article.created_at.desc())\
                         .limit(12 - len(featured)).all()
    all_articles = featured + extra
    
    return render_template('home.html', articles=all_articles)


# ----------------------
# Article Detail route
# ----------------------
@main_bp.route('/article/<int:article_id>')
def article_detail(article_id):
    article = Article.query.get_or_404(article_id)

    # Restrict unpublished articles to admins
    if not article.is_published and (
        not current_user.is_authenticated or not current_user.is_admin
    ):
        abort(403)

    # Pass a form instance just for CSRF
    form = ArticleForm()
    return render_template(
        'article_detail.html',
        title=article.title,
        article=article,
        form=form  # <-- now csrf_token is available
    )


# ----------------------
# Search route
# ----------------------
@main_bp.route('/search')
def search():
    form = SearchForm(request.args)
    category = request.args.get('category')
    results = []
    query = form.q.data.strip() if form.q.data else ''

    if query:
        search_term = f"%{query}%"

        q = Article.query.filter(
            Article.is_published == True,
            or_(
                Article.title.ilike(search_term),
                Article.content.ilike(search_term)
            )
        )

        if category:
            q = q.join(Category).filter(Category.name == category)

        results = q.order_by(Article.created_at.desc()).limit(20).all()

    return render_template(
        'search.html',
        form=form,
        results=results,
        query=query,
        category=category
    )


# ----------------------
# Register route
# ----------------------
@main_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('main.home'))

    form = RegistrationForm()

    if form.validate_on_submit():
        user = User(
            username=form.username.data,
            email=form.email.data
        )
        user.set_password(form.password.data)

        db.session.add(user)
        db.session.commit()

        flash('Registration successful! You can now log in.', 'success')
        return redirect(url_for('main.login'))

    return render_template(
        'register.html',
        title='Register',
        form=form
    )


# ----------------------
# Login route
# ----------------------
@main_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.home'))

    form = LoginForm()

    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()

        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)

            next_page = request.args.get('next')
            flash('Login successful!', 'success')
            return redirect(next_page or url_for('main.home'))
        else:
            flash('Login failed. Check email and password.', 'danger')

    return render_template(
        'login.html',
        title='Login',
        form=form
    )


# ----------------------
# Admin — Create Article
# ----------------------
@main_bp.route('/admin/article/create', methods=['GET', 'POST'])
@login_required
def article_create():
    if not current_user.is_admin:
        flash('Only administrators can create articles.', 'danger')
        return redirect(url_for('main.home'))

    form = ArticleForm()

    if form.validate_on_submit():
        article = Article(
            title=form.title.data,
            content=form.content.data,
            category_id=form.category_id.data,
            is_published=form.is_published.data,
            author_id=current_user.id
        )

        # Handle image upload
        if form.cover_image.data:
            filename = secure_filename(form.cover_image.data.filename)
            # Add timestamp to filename to make it unique
            unique_filename = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{filename}"
            # Save file to upload folder
            file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_filename)
            form.cover_image.data.save(file_path)
            # Store relative path in database (for url_for('static', filename='...'))
            article.cover_image = f"articles/{unique_filename}"

        db.session.add(article)
        db.session.commit()

        flash('Article created successfully!', 'success')
        return redirect(url_for('main.article_detail', article_id=article.id))

    return render_template(
        'article_create.html',
        title='Create New Article',
        form=form
    )


# ----------------------
# Admin — Edit Article
# ----------------------
@main_bp.route('/admin/article/<int:article_id>/edit', methods=['GET', 'POST'])
@login_required
def article_edit(article_id):
    if not current_user.is_admin:
        flash('Only administrators can edit articles.', 'danger')
        return redirect(url_for('main.home'))
    
    article = Article.query.get_or_404(article_id)
    
    form = ArticleForm(obj=article)  # Pre-fill form with existing article data
    
    if form.validate_on_submit():
        article.title = form.title.data
        article.content = form.content.data
        article.category_id = form.category_id.data
        article.is_published = form.is_published.data
        article.updated_at = datetime.utcnow()
        
        # Handle image upload (if a new image was provided)
        if form.cover_image.data:
            # Delete old cover image if it exists
            if article.cover_image:
                old_path = os.path.join(current_app.config['UPLOAD_FOLDER'], 
                                       article.cover_image.split('/')[-1])
                if os.path.exists(old_path):
                    os.remove(old_path)
            
            # Save new image
            filename = secure_filename(form.cover_image.data.filename)
            unique_filename = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{filename}"
            file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_filename)
            form.cover_image.data.save(file_path)
            article.cover_image = f"articles/{unique_filename}"
        
        db.session.commit()
        
        flash(f'Article "{article.title}" updated successfully!', 'success')
        return redirect(url_for('main.article_detail', article_id=article.id))
    
    return render_template('article_edit.html', 
                          title=f'Edit: {article.title}',
                          form=form,
                          article=article)


# ----------------------
# Admin — Delete Article
# ----------------------
@main_bp.route('/admin/article/<int:article_id>/delete', methods=['POST'])
@login_required
def article_delete(article_id):
    if not current_user.is_admin:
        flash('Unauthorized action.', 'danger')
        return redirect(url_for('main.home'))

    article = Article.query.get_or_404(article_id)
    
    # Delete cover image file if it exists
    if article.cover_image:
        file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], 
                                article.cover_image.split('/')[-1])
        if os.path.exists(file_path):
            os.remove(file_path)

    db.session.delete(article)
    db.session.commit()

    flash('Article deleted successfully.', 'success')
    return redirect(url_for('main.home'))


# ----------------------
# Logout route
# ----------------------
@main_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('main.home'))
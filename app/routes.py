from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_user, logout_user, login_required, current_user
from sqlalchemy import or_
from datetime import datetime

from . import forms
from .models import User, db, Article, Category
from .forms import RegistrationForm, LoginForm, ArticleForm, SearchForm
from app.forms import ArticleForm

main_bp = Blueprint('main', __name__)

# ----------------------
# Home route — show latest 12 published articles
# ----------------------
@main_bp.route('/')
def home():
    articles = Article.query.filter_by(is_published=True) \
                            .order_by(Article.created_at.desc()) \
                            .limit(12).all()

    return render_template('home.html', title='Latest News', articles=articles)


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
            author_id=current_user.id  # Make sure your model has this
        )

        db.session.add(article)
        db.session.commit()

        flash('Article created successfully!', 'success')
        return redirect(url_for('main.home'))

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
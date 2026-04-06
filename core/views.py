from django.shortcuts import render, redirect,get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from .models import Product,CartItem, Order, OrderItem,Admin
from .forms import CheckoutForm,AdminLoginForm
from django.http import HttpResponseForbidden
from .forms import ProductForm
import csv
from django.http import HttpResponse
from .models import Order, OrderItem
from django.db.models import Count, Sum
from django.db.models.functions import TruncMonth
from django.http import JsonResponse
from .models import Order, OrderItem
import calendar

def sales_data(request):
    from django.db.models import F, FloatField, ExpressionWrapper

    # Monthly sales count
    monthly_sales = (
        Order.objects
        .annotate(month=TruncMonth('created_at'))
        .values('month')
        .annotate(total_orders=Count('id'))
        .order_by('month')
    )
    monthly_labels = [item['month'].strftime('%B') for item in monthly_sales]
    monthly_counts = [item['total_orders'] for item in monthly_sales]

    # Product sales (Pie chart)
    product_sales = (
        OrderItem.objects
        .values('product__name')
        .annotate(total_sold=Sum('quantity'))
        .order_by('-total_sold')[:5]
    )
    product_labels = [item['product__name'] for item in product_sales]
    product_data = [item['total_sold'] for item in product_sales]

    # Total Revenue = sum of quantity * product price
    revenue_expr = ExpressionWrapper(
        F('quantity') * F('product__price'),
        output_field=FloatField()
    )
    total_revenue = OrderItem.objects.annotate(
        revenue=revenue_expr
    ).aggregate(total=Sum('revenue'))['total'] or 0.0

    return JsonResponse({
        'monthly_labels': monthly_labels,
        'monthly_counts': monthly_counts,
        'product_labels': product_labels,
        'product_data': product_data,
        'total_revenue': total_revenue
    })

def login_view(request):
    if request.method == 'POST':
        uname = request.POST['username']
        pwd = request.POST['password']
        user = authenticate(request, username=uname, password=pwd)
        if user is not None:
            login(request, user)
            return redirect('dashboard')
        else:
            messages.error(request, 'Invalid credentials')
    return render(request, 'core/login.html')


def export_orders_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="orders.csv"'

    writer = csv.writer(response)
    writer.writerow(['Order ID', 'Username', 'Name', 'Phone', 'Address', 'Product', 'Quantity', 'Date'])

    orders = Order.objects.all().order_by('-created_at')

    for order in orders:
        for item in order.items.all():
            writer.writerow([
                order.id,
                order.user.username,
                order.name,
                order.phone,
                order.address,
                item.product.name,
                item.quantity,
                order.created_at.strftime('%Y-%m-%d %H:%M:%S')
            ])

    return response

def view_orders(request):
    orders = Order.objects.prefetch_related('items__product', 'user').order_by('-created_at')
    return render(request, 'admin/view_orders.html', {'orders': orders})

def manage_inventory(request):
    admin_id = request.session.get('admin_id')
    if not admin_id:
        return HttpResponseForbidden("You are not authorized to access this page.")

    products = Product.objects.all()
    return render(request, 'core/manage_inventory.html', {'products': products})

def edit_product(request, product_id):
    admin_id = request.session.get('admin_id')
    if not admin_id:
        return HttpResponseForbidden("You are not authorized to access this page.")

    product = get_object_or_404(Product, id=product_id)
    
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            form.save()
            return redirect('manage_inventory')
    else:
        form = ProductForm(instance=product)

    return render(request, 'core/edit_product.html', {'form': form})

def delete_product(request, product_id):
    admin_id = request.session.get('admin_id')
    if not admin_id:
        return HttpResponseForbidden("You are not authorized to access this page.")

    product = get_object_or_404(Product, id=product_id)
    product.delete()
    return redirect('manage_inventory')

def register_view(request):
    if request.method == 'POST':
        uname = request.POST['username']
        email = request.POST['email']
        pwd = request.POST['password']
        user = User.objects.create_user(username=uname, email=email, password=pwd)
        user.save()
        return redirect('login')
    return render(request, 'core/register.html')

@login_required
def dashboard_view(request):
    products = Product.objects.all()
    return render(request, 'core/dashboard.html', {'products': products})


def logout_view(request):
    logout(request)
    return redirect('login')



def place_order(request, product_id):
    product = get_object_or_404(Product, id=product_id)

    if request.method == 'POST':
        quantity = int(request.POST.get('quantity', 1))
        cart_item, created = CartItem.objects.get_or_create(
            user=request.user,
            product=product
        )
        if not created:
            cart_item.quantity += quantity
        else:
            cart_item.quantity = quantity
        cart_item.save()
        return redirect('view_cart')

    return render(request, 'place_order.html', {'product': product})

def view_cart(request):
    cart_items = CartItem.objects.filter(user=request.user)
    total = sum(item.total_price() for item in cart_items)
    return render(request, 'view_cart.html', {'cart_items': cart_items, 'total': total})


def remove_from_cart(request, item_id):
    item = get_object_or_404(CartItem, id=item_id, user=request.user)
    item.delete()
    return redirect('view_cart')  # Adjust 

def checkout(request):
    cart_items = CartItem.objects.filter(user=request.user)
    if not cart_items.exists():
        return redirect('view_cart')  # Redirect if cart is empty

    if request.method == 'POST':
        form = CheckoutForm(request.POST)
        if form.is_valid():
            order = Order.objects.create(
                user=request.user,
                name=form.cleaned_data['name'],
                phone=form.cleaned_data['phone'],
                address=form.cleaned_data['address'],
            )
            for item in cart_items:
                OrderItem.objects.create(
                    order=order,
                    product=item.product,
                    quantity=item.quantity,
                )
            cart_items.delete()  # Empty cart after ordering
            return render(request, 'checkout_success.html', {'order': order})
    else:
        form = CheckoutForm()

    return render(request, 'checkout.html', {'form': form, 'cart_items': cart_items})

def admin_login(request):
    error = ""
    if request.method == 'POST':
        form = AdminLoginForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data['username']
            password = form.cleaned_data['password']

            try:
                admin = Admin.objects.get(username=username, password=password)
                request.session['admin_id'] = admin.id
                return redirect('admin_dashboard')
            except Admin.DoesNotExist:
                error = "Invalid username or password"
    else:
        form = AdminLoginForm()

    return render(request, 'core/admin_login.html', {'form': form, 'error': error})

def admin_dashboard(request):
    if not request.session.get('admin_authenticated'):
        return redirect('admin_login')

    return render(request, 'admin_dashboard.html')


def view_all_products(request):
    products = Product.objects.all()
    return render(request, 'view_all_products.html', {'products': products})

def admin_dashboard(request):
    admin_id = request.session.get('admin_id')
    if not admin_id:
        return HttpResponseForbidden("You are not logged in as admin.")
    
    return render(request, 'core/admin_dashboard.html')

def admin_logout(request):
    request.session.flush()
    return redirect('admin_login')

def add_product(request):
    admin_id = request.session.get('admin_id')
    if not admin_id:
        return HttpResponseForbidden("You are not authorized to access this page.")

    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            return redirect('admin_dashboard')
    else:
        form = ProductForm()

    return render(request, 'core/add_product.html', {'form': form})

@login_required
def order_history(request):
    orders = Order.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'order_history.html', {'orders': orders})

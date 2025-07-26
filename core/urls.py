from .views import view_orders,export_orders_csv
from django.urls import path
urlpatterns = [
    # other routes...
    path('admin/view-orders/', view_orders, name='view_orders'),
    path('admin/export-orders/', export_orders_csv, name='export_orders_csv'),
]

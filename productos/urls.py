from django.urls import path

from . import views


app_name = "productos"

urlpatterns = [
    path("", views.lista_productos, name="lista"),
    path("nuevo/", views.crear_producto, name="crear"),
    path("<int:pk>/editar/", views.editar_producto, name="editar"),
    path("exportar-excel/", views.exportar_productos_excel, name="exportar_productos_excel"),
    path("importar/", views.importar_productos, name="importar_productos"),
    path("categorias/", views.lista_categorias, name="categorias"),
    path("categorias/crear-rapida/", views.crear_categoria_rapida, name="crear_categoria_rapida"),
    path("categorias/<int:pk>/editar/", views.editar_categoria, name="editar_categoria"),
    path("categorias/<int:pk>/eliminar/", views.eliminar_categoria, name="eliminar_categoria"),
    path("inventario/", views.inventario, name="inventario"),
    path("inventario/exportar-excel/", views.exportar_inventario_excel, name="exportar_excel"),
    path("<int:pk>/ajustar-stock/", views.ajustar_stock, name="ajustar_stock"),
]

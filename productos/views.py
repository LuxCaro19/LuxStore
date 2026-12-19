import csv
import io
import json
import re
import unicodedata

from django.db import transaction
from django.db.models import Count, F, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from usuarios.decorators import admin_required

from .forms import ProductoForm
from .models import Categoria, Producto


@admin_required
def lista_productos(request):
    busqueda = request.GET.get("q", "").strip()

    productos_qs = Producto.objects.select_related("categoria").all().order_by("nombre")

    if busqueda:
        productos_qs = productos_qs.filter(
            Q(nombre__icontains=busqueda)
            | Q(codigo_barras__icontains=busqueda)
            | Q(categoria__nombre__icontains=busqueda)
        )

    productos_data = []
    for p in productos_qs:
        if not p.activo:
            estado = "inactivo"
            estado_label = "Inactivo"
        elif p.stock_actual == 0:
            estado = "agotado"
            estado_label = "Agotado"
        elif p.stock_actual <= p.stock_minimo:
            estado = "bajo"
            estado_label = "Stock bajo"
        else:
            estado = "disponible"
            estado_label = "Disponible"

        productos_data.append({
            "id": p.id,
            "nombre": p.nombre,
            "codigo_barras": p.codigo_barras or "",
            "precio": p.precio,
            "stock_actual": p.stock_actual,
            "stock_minimo": p.stock_minimo,
            "activo": p.activo,
            "categoria_id": str(p.categoria_id) if p.categoria_id else "sin",
            "categoria_nombre": p.categoria.nombre if p.categoria else "Sin categoría",
            "estado": estado,
            "estado_label": estado_label,
            "edit_url": reverse("productos:editar", kwargs={"pk": p.id}),
        })

    categorias = Categoria.objects.filter(activo=True).order_by("nombre")

    return render(
        request,
        "productos/lista.html",
        {
            "productos_data": productos_data,
            "total_productos": len(productos_data),
            "categorias": categorias,
            "busqueda": busqueda,
        },
    )


@admin_required
def crear_producto(request):
    if request.method == "POST":
        form = ProductoForm(request.POST)

        if form.is_valid():
            producto = form.save()

            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return JsonResponse(
                    {
                        "ok": True,
                        "mensaje": "Producto creado con éxito",
                        "redirect_url": reverse("productos:lista"),
                        "producto": {
                            "id": producto.id,
                            "nombre": producto.nombre,
                        },
                    }
                )

            return redirect("productos:lista")

        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            errores = {
                campo: [error["message"] for error in lista]
                for campo, lista in form.errors.get_json_data().items()
            }

            return JsonResponse(
                {
                    "ok": False,
                    "errores": errores,
                },
                status=400,
            )

    else:
        form = ProductoForm()

    return render(
        request,
        "productos/crear.html",
        {
            "form": form,
        },
    )


@admin_required
def editar_producto(request, pk):
    producto = get_object_or_404(Producto, pk=pk)

    if request.method == "POST":
        form = ProductoForm(
            request.POST,
            instance=producto,
        )

        if form.is_valid():
            producto = form.save()

            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return JsonResponse(
                    {
                        "ok": True,
                        "mensaje": "Cambios guardados",
                        "producto": {
                            "id": producto.id,
                            "nombre": producto.nombre,
                            "codigo_barras": producto.codigo_barras,
                            "precio": producto.precio,
                            "stock_actual": producto.stock_actual,
                            "stock_minimo": producto.stock_minimo,
                            "activo": producto.activo,
                        },
                    }
                )

            return redirect(
                "productos:editar",
                pk=producto.pk,
            )

        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            errores = {
                campo: [
                    error["message"]
                    for error in lista
                ]
                for campo, lista in form.errors.get_json_data().items()
            }

            return JsonResponse(
                {
                    "ok": False,
                    "errores": errores,
                },
                status=400,
            )

    else:
        form = ProductoForm(instance=producto)

    return render(
        request,
        "productos/editar.html",
        {
            "form": form,
            "producto": producto,
        },
    )


@admin_required
def inventario(request):
    busqueda = request.GET.get("q", "").strip()

    productos_qs = Producto.objects.select_related("categoria").filter(
        activo=True
    ).order_by("nombre")

    if busqueda:
        productos_qs = productos_qs.filter(
            Q(nombre__icontains=busqueda)
            | Q(codigo_barras__icontains=busqueda)
            | Q(categoria__nombre__icontains=busqueda)
        )

    productos_data = []
    total_productos = 0
    productos_quiebre = 0
    productos_sin_stock = 0

    for p in productos_qs:
        total_productos += 1
        if p.stock_actual == 0:
            estado = "empty"
            estado_label = "Sin stock"
            productos_sin_stock += 1
        elif p.stock_actual <= p.stock_minimo:
            estado = "low"
            estado_label = "Stock bajo"
            productos_quiebre += 1
        else:
            estado = "ok"
            estado_label = "Disponible"

        if p.stock_actual == 0:
            pct = 0
        elif p.stock_minimo > 0:
            pct = min(100, int((p.stock_actual / (p.stock_minimo * 2)) * 100))
        else:
            pct = 100

        productos_data.append({
            "id": p.id,
            "nombre": p.nombre,
            "codigo_barras": p.codigo_barras or "",
            "precio": p.precio,
            "stock_actual": p.stock_actual,
            "stock_minimo": p.stock_minimo,
            "categoria_id": str(p.categoria_id) if p.categoria_id else "sin",
            "categoria_nombre": p.categoria.nombre if p.categoria else "Sin categoría",
            "estado": estado,
            "estado_label": estado_label,
            "pct": pct,
            "edit_url": reverse("productos:editar", kwargs={"pk": p.id}),
        })

    categorias = Categoria.objects.filter(activo=True).order_by("nombre")

    return render(
        request,
        "productos/inventario.html",
        {
            "productos_data": productos_data,
            "categorias": categorias,
            "busqueda": busqueda,
            "total_productos": total_productos,
            "productos_quiebre": productos_quiebre,
            "productos_sin_stock": productos_sin_stock,
        },
    )


@admin_required
def ajustar_stock(request, pk):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Método no permitido"}, status=405)

    producto = get_object_or_404(Producto, pk=pk)

    try:
        cantidad = int(request.POST.get("cantidad", 0))
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "Cantidad inválida"}, status=400)

    nuevo_stock = producto.stock_actual + cantidad
    if nuevo_stock < 0:
        return JsonResponse({"ok": False, "error": "El stock no puede quedar en negativo"}, status=400)

    producto.stock_actual = nuevo_stock
    producto.save(update_fields=["stock_actual"])

    if producto.stock_actual == 0:
        estado = "empty"
        estado_label = "Sin stock"
    elif producto.stock_actual <= producto.stock_minimo:
        estado = "low"
        estado_label = "Stock bajo"
    else:
        estado = "ok"
        estado_label = "Disponible"

    return JsonResponse({
        "ok": True,
        "producto_id": producto.id,
        "stock_actual": producto.stock_actual,
        "stock_minimo": producto.stock_minimo,
        "estado": estado,
        "estado_label": estado_label,
        "mensaje": f"Stock actualizado a {producto.stock_actual} unid.",
    })


@admin_required
def exportar_inventario_excel(request):
    """
    Genera y descarga un archivo Excel (.xlsx) con el inventario completo,
    precios, márgenes, existencias y valorización total del stock.
    """
    import io
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    productos = Producto.objects.filter(activo=True).order_by("nombre")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Inventario"
    ws.views.sheetView[0].showGridLines = True

    font_titulo = Font(name="Segoe UI", size=13, bold=True, color="1E293B")
    font_sub = Font(name="Segoe UI", size=9, italic=True, color="64748B")
    font_header = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
    font_row = Font(name="Segoe UI", size=10, color="0F172A")
    font_bold = Font(name="Segoe UI", size=10, bold=True, color="0F172A")

    fill_header = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    fill_total = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
    fill_alt = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    thin_border = Border(
        left=Side(style="thin", color="E2E8F0"),
        right=Side(style="thin", color="E2E8F0"),
        top=Side(style="thin", color="E2E8F0"),
        bottom=Side(style="thin", color="E2E8F0"),
    )
    double_bottom_border = Border(
        left=Side(style="thin", color="E2E8F0"),
        right=Side(style="thin", color="E2E8F0"),
        top=Side(style="thin", color="E2E8F0"),
        bottom=Side(style="double", color="0F172A"),
    )

    ws["A1"] = "LuxStore - Inventario Valorizado de Productos"
    ws["A1"].font = font_titulo
    ws["A2"] = f"Generado el: {timezone.localtime().strftime('%d/%m/%Y %H:%M')} | Total productos activos: {productos.count()}"
    ws["A2"].font = font_sub

    headers = [
        "ID", "Código de Barras", "Producto", "Precio Compra ($)",
        "Margen (%)", "Precio Venta ($)", "Stock Actual", "Stock Mínimo",
        "Estado", "Valorización Stock ($)"
    ]

    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=4, column=col_idx, value=h)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = Alignment(horizontal="center" if col_idx in [1, 2, 7, 8, 9] else ("right" if col_idx in [4, 5, 6, 10] else "left"))
        cell.border = thin_border

    row_idx = 5
    for p in productos:
        if p.stock_actual == 0:
            estado_str = "Agotado"
        elif p.stock_actual <= p.stock_minimo:
            estado_str = "Stock bajo"
        else:
            estado_str = "Disponible"

        row_data = [
            p.id,
            p.codigo_barras or "-",
            p.nombre,
            p.precio_compra or 0,
            float(p.porcentaje_ganancia or 0) / 100,
            p.precio,
            p.stock_actual,
            p.stock_minimo,
            estado_str,
            f"=F{row_idx}*G{row_idx}",
        ]

        for col_idx, val in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.font = font_row
            cell.border = thin_border
            if row_idx % 2 == 0:
                cell.fill = fill_alt

            if col_idx in [1, 2, 9]:
                cell.alignment = Alignment(horizontal="center")
            elif col_idx in [7, 8]:
                cell.number_format = '#,##0'
                cell.alignment = Alignment(horizontal="center")
            elif col_idx == 5:
                cell.number_format = '0.0%'
                cell.alignment = Alignment(horizontal="right")
            elif col_idx in [4, 6, 10]:
                cell.number_format = '"$"#,##0'
                cell.alignment = Alignment(horizontal="right")

        row_idx += 1

    if row_idx > 5:
        total_label = ws.cell(row=row_idx, column=6, value="TOTALES:")
        total_label.font = font_bold
        total_label.alignment = Alignment(horizontal="right")
        total_label.border = double_bottom_border
        total_label.fill = fill_total

        total_stock = ws.cell(row=row_idx, column=7, value=f"=SUM(G5:G{row_idx-1})")
        total_stock.font = font_bold
        total_stock.number_format = '#,##0'
        total_stock.alignment = Alignment(horizontal="center")
        total_stock.border = double_bottom_border
        total_stock.fill = fill_total

        for c in [8, 9]:
            cell_blank = ws.cell(row=row_idx, column=c)
            cell_blank.border = double_bottom_border
            cell_blank.fill = fill_total

        total_val = ws.cell(row=row_idx, column=10, value=f"=SUM(J5:J{row_idx-1})")
        total_val.font = font_bold
        total_val.number_format = '"$"#,##0'
        total_val.alignment = Alignment(horizontal="right")
        total_val.border = double_bottom_border
        total_val.fill = fill_total

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    filename = f"LuxStore_Inventario_{timezone.localdate().strftime('%Y%m%d')}.xlsx"
    response = HttpResponse(
        buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


# =====================================================================
# GESTIÓN DE CATEGORÍAS
# =====================================================================

@admin_required
def lista_categorias(request):
    """Lista todas las categorías con el conteo de productos asociados."""
    categorias = (
        Categoria.objects.annotate(total_productos=Count("productos"))
        .order_by("nombre")
    )
    total_categorias = categorias.count()
    total_activas = categorias.filter(activo=True).count()
    sin_categoria_count = Producto.objects.filter(categoria__isnull=True).count()

    return render(
        request,
        "productos/categorias.html",
        {
            "categorias": categorias,
            "total_categorias": total_categorias,
            "total_activas": total_activas,
            "sin_categoria_count": sin_categoria_count,
        },
    )


@require_POST
@admin_required
def crear_categoria_rapida(request):
    """Crea una categoría vía AJAX desde el formulario de producto o desde Gestión de Categorías."""
    nombre = ""
    if request.content_type and "application/json" in request.content_type:
        try:
            data = json.loads(request.body.decode("utf-8"))
            nombre = (data.get("nombre") or "").strip()
        except Exception:
            nombre = ""
    else:
        nombre = (request.POST.get("nombre") or "").strip()

    if not nombre:
        return JsonResponse({"ok": False, "mensaje": "Ingresa un nombre para la categoría."}, status=400)

    if len(nombre) > 80:
        return JsonResponse({"ok": False, "mensaje": "El nombre no puede superar los 80 caracteres."}, status=400)

    existente = Categoria.objects.filter(nombre__iexact=nombre).first()
    if existente:
        if not existente.activo:
            existente.activo = True
            existente.save(update_fields=["activo"])
        return JsonResponse({
            "ok": True,
            "existente": True,
            "categoria": {"id": existente.id, "nombre": existente.nombre},
            "mensaje": f"Categoría '{existente.nombre}' seleccionada.",
        })

    categoria = Categoria.objects.create(nombre=nombre)
    return JsonResponse({
        "ok": True,
        "existente": False,
        "categoria": {"id": categoria.id, "nombre": categoria.nombre},
        "mensaje": f"Categoría '{categoria.nombre}' creada.",
    })


@require_POST
@admin_required
def editar_categoria(request, pk):
    """Renombra o cambia el estado de una categoría existente."""
    categoria = get_object_or_404(Categoria, pk=pk)
    nombre = (request.POST.get("nombre") or "").strip()

    if not nombre:
        return JsonResponse({"ok": False, "mensaje": "El nombre no puede estar vacío."}, status=400)

    duplicada = Categoria.objects.filter(nombre__iexact=nombre).exclude(pk=categoria.pk).first()
    if duplicada:
        return JsonResponse({"ok": False, "mensaje": f"Ya existe otra categoría llamada '{duplicada.nombre}'."}, status=400)

    categoria.nombre = nombre
    if "activo" in request.POST:
        categoria.activo = request.POST.get("activo") in ("true", "1", "on", "True")
    categoria.save()

    return JsonResponse({
        "ok": True,
        "categoria": {"id": categoria.id, "nombre": categoria.nombre, "activo": categoria.activo},
        "mensaje": "Categoría actualizada.",
    })


@require_POST
@admin_required
def eliminar_categoria(request, pk):
    """Elimina una categoría (los productos asociados pasan a Sin categoría)."""
    categoria = get_object_or_404(Categoria, pk=pk)
    nombre = categoria.nombre
    categoria.delete()
    return JsonResponse({"ok": True, "mensaje": f"Categoría '{nombre}' eliminada."})


# =====================================================================
# EXPORTAR E IMPORTAR PRODUCTOS (EXCEL / CSV / TSV)
# =====================================================================

@admin_required
def exportar_productos_excel(request):
    """
    Exporta el catálogo completo de productos en un formato .xlsx limpio
    compatible para edición y re-importación en LuxStore.
    """
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    productos = Producto.objects.select_related("categoria").all().order_by("nombre")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Productos"
    ws.views.sheetView[0].showGridLines = True

    font_header = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
    font_row = Font(name="Segoe UI", size=10, color="0F172A")
    fill_header = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    fill_alt = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    thin_border = Border(
        left=Side(style="thin", color="E2E8F0"),
        right=Side(style="thin", color="E2E8F0"),
        top=Side(style="thin", color="E2E8F0"),
        bottom=Side(style="thin", color="E2E8F0"),
    )

    headers = [
        "Codigo",
        "Descripcion",
        "Precio Costo",
        "Precio Venta",
        "Inventario",
        "Inv. Minimo",
        "Departamento",
    ]

    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=h)
        cell.font = font_header
        cell.fill = fill_header
        cell.border = thin_border
        cell.alignment = Alignment(horizontal="center" if col_idx in [1, 5, 6] else ("right" if col_idx in [3, 4] else "left"))

    for row_idx, p in enumerate(productos, start=2):
        row_data = [
            p.codigo_barras or "",
            p.nombre,
            p.precio_compra or 0,
            p.precio,
            p.stock_actual,
            p.stock_minimo,
            p.categoria.nombre if p.categoria else "- Sin Departamento -",
        ]
        for col_idx, val in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.font = font_row
            cell.border = thin_border
            if row_idx % 2 == 0:
                cell.fill = fill_alt
            if col_idx in [3, 4]:
                cell.number_format = '"$"#,##0'
                cell.alignment = Alignment(horizontal="right")
            elif col_idx in [5, 6]:
                cell.number_format = '#,##0'
                cell.alignment = Alignment(horizontal="center")

    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 48)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    filename = f"LuxStore_Productos_{timezone.localdate().strftime('%Y%m%d')}.xlsx"
    response = HttpResponse(
        buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def _normalizar_texto_col(texto):
    if texto is None:
        return ""
    s = str(texto).strip().lower()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s)


def _parse_precio_import(val):
    if val is None:
        return 0
    if isinstance(val, (int, float)):
        return max(0, int(round(val)))
    s = str(val).strip().upper()
    if not s or s in ("N/A", "-", "NONE"):
        return 0
    # Remover simbolo $, espacios y puntos de miles; si trae coma decimal, cortar ahi
    s = s.replace("$", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").split(",")[0]
    elif "." in s:
        partes = s.split(".")
        if all(len(p) == 3 for p in partes[1:]):
            s = "".join(partes)
        else:
            s = partes[0]
    elif "," in s:
        partes = s.split(",")
        if all(len(p) == 3 for p in partes[1:]):
            s = "".join(partes)
        else:
            s = partes[0]
    digits = re.sub(r"[^\d]", "", s)
    return int(digits) if digits else 0


def _parse_stock_import(val):
    if val is None:
        return 0
    if isinstance(val, (int, float)):
        return max(0, int(round(val)))
    s = str(val).strip().upper()
    if not s or s in ("N/A", "-", "NONE", "NA"):
        return 0
    s = s.replace(",", ".").replace(" ", "")
    try:
        return max(0, int(round(float(s))))
    except ValueError:
        digits = re.sub(r"[^\d]", "", s)
        return int(digits) if digits else 0


def _leer_filas_importacion(archivo):
    nombre = archivo.name.lower()
    raw_bytes = archivo.read()

    if nombre.endswith(".xlsx"):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        ws = wb.active
        filas = []
        for row in ws.iter_rows(values_only=True):
            if row and any(c is not None and str(c).strip() != "" for c in row):
                filas.append(list(row))
        wb.close()
        return filas

    # CSV / TSV / TXT
    texto = None
    for enc in ("utf-8-sig", "utf-8", "latin-1", "cp1252"):
        try:
            texto = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if texto is None:
        raise ValueError("No se pudo leer la codificación del archivo. Guárdalo en UTF-8 o Excel (.xlsx).")

    lineas = [ln for ln in texto.splitlines() if ln.strip()]
    if not lineas:
        return []

    primera = lineas[0]
    if "\t" in primera:
        delim = "\t"
    elif ";" in primera:
        delim = ";"
    else:
        delim = ","

    reader = csv.reader(lineas, delimiter=delim)
    return [row for row in reader if row and any(str(c).strip() != "" for c in row)]


@require_POST
@admin_required
def importar_productos(request):
    """
    Importa masivamente productos desde archivos .xlsx, .csv o .tsv.
    Soporta formato estándar LuxStore y exportaciones POS (Codigo, Descripcion,
    Precio Costo, Precio Venta, Inventario, Inv. Minimo, Departamento).
    """
    archivo = request.FILES.get("archivo")
    if not archivo:
        return JsonResponse({"ok": False, "mensaje": "Debes seleccionar un archivo (.xlsx, .csv o .tsv)."}, status=400)

    ext = archivo.name.lower()
    if not ext.endswith((".xlsx", ".csv", ".tsv", ".txt")):
        return JsonResponse(
            {"ok": False, "mensaje": "Formato no soportado. Usa Excel (.xlsx), CSV (.csv) o texto tabulado (.tsv/.txt)."},
            status=400,
        )

    try:
        filas = _leer_filas_importacion(archivo)
    except Exception as exc:
        return JsonResponse({"ok": False, "mensaje": f"Error al leer el archivo: {exc}"}, status=400)

    if len(filas) < 2:
        return JsonResponse({"ok": False, "mensaje": "El archivo no contiene filas de datos para importar."}, status=400)

    headers_raw = [_normalizar_texto_col(h) for h in filas[0]]
    alias_mapa = {
        "codigo": "codigo",
        "codigo_barras": "codigo",
        "codigo de barras": "codigo",
        "cod": "codigo",
        "descripcion": "nombre",
        "nombre": "nombre",
        "producto": "nombre",
        "precio costo": "precio_compra",
        "costo": "precio_compra",
        "precio_compra": "precio_compra",
        "precio compra": "precio_compra",
        "precio venta": "precio",
        "precio": "precio",
        "venta": "precio",
        "p. venta": "precio",
        "inventario": "stock_actual",
        "stock": "stock_actual",
        "stock_actual": "stock_actual",
        "stock actual": "stock_actual",
        "inv. minimo": "stock_minimo",
        "inv minimo": "stock_minimo",
        "stock_minimo": "stock_minimo",
        "stock minimo": "stock_minimo",
        "minimo": "stock_minimo",
        "departamento": "departamento",
        "categoria": "departamento",
        "depto": "departamento",
    }

    col_idx = {}
    for idx, h in enumerate(headers_raw):
        campo = alias_mapa.get(h)
        if campo and campo not in col_idx:
            col_idx[campo] = idx

    if "nombre" not in col_idx and "codigo" not in col_idx:
        return JsonResponse(
            {
                "ok": False,
                "mensaje": "No se encontraron las columnas esperadas (Codigo / Descripcion / Precio Venta).",
            },
            status=400,
        )

    def get_val(row, campo):
        idx = col_idx.get(campo)
        if idx is None or idx >= len(row):
            return ""
        return row[idx]

    creados = 0
    actualizados = 0
    omitidos = 0
    categorias_creadas = 0
    errores = []

    categorias_cache = {c.nombre.strip().lower(): c for c in Categoria.objects.all()}
    productos_por_codigo = {
        p.codigo_barras.strip(): p
        for p in Producto.objects.filter(codigo_barras__isnull=False)
        if p.codigo_barras
    }
    productos_por_nombre = {p.nombre.strip().lower(): p for p in Producto.objects.all()}

    sin_depto_valores = {
        "",
        "- sin departamento -",
        "sin departamento",
        "sin categoria",
        "ninguna",
        "n/a",
        "-",
    }

    with transaction.atomic():
        for num_fila, row in enumerate(filas[1:], start=2):
            try:
                raw_codigo = str(get_val(row, "codigo") or "").strip()
                raw_nombre = str(get_val(row, "nombre") or "").strip()

                if not raw_codigo and not raw_nombre:
                    omitidos += 1
                    continue

                if not raw_nombre:
                    nombre_final = f"Producto {raw_codigo}" if raw_codigo.isdigit() else raw_codigo
                else:
                    nombre_final = raw_nombre

                nombre_final = nombre_final[:150]
                codigo_final = raw_codigo[:50] if raw_codigo else None

                precio_compra = _parse_precio_import(get_val(row, "precio_compra"))
                precio_venta = _parse_precio_import(get_val(row, "precio"))
                stock_actual = _parse_stock_import(get_val(row, "stock_actual"))
                stock_minimo = _parse_stock_import(get_val(row, "stock_minimo"))

                if precio_compra > 0 and precio_venta >= precio_compra:
                    margen = round(((precio_venta - precio_compra) / precio_compra) * 100, 2)
                    margen = min(margen, 999.99)
                else:
                    margen = 0

                depto_raw = str(get_val(row, "departamento") or "").strip()
                depto_key = depto_raw.lower()
                if depto_key in sin_depto_valores:
                    categoria_obj = None
                else:
                    depto_limpio = depto_raw[:80]
                    categoria_obj = categorias_cache.get(depto_limpio.lower())
                    if not categoria_obj:
                        categoria_obj = Categoria.objects.create(nombre=depto_limpio)
                        categorias_cache[depto_limpio.lower()] = categoria_obj
                        categorias_creadas += 1

                producto_obj = None
                if codigo_final:
                    producto_obj = productos_por_codigo.get(codigo_final)
                if not producto_obj:
                    producto_obj = productos_por_nombre.get(nombre_final.lower())

                if producto_obj:
                    producto_obj.nombre = nombre_final
                    if codigo_final and codigo_final not in productos_por_codigo:
                        producto_obj.codigo_barras = codigo_final
                        productos_por_codigo[codigo_final] = producto_obj
                    producto_obj.precio_compra = precio_compra if precio_compra > 0 else None
                    producto_obj.porcentaje_ganancia = margen
                    producto_obj.precio = precio_venta
                    producto_obj.stock_actual = stock_actual
                    producto_obj.stock_minimo = stock_minimo
                    if categoria_obj is not None:
                        producto_obj.categoria = categoria_obj
                    producto_obj.activo = True
                    producto_obj.save()
                    actualizados += 1
                else:
                    producto_obj = Producto.objects.create(
                        codigo_barras=codigo_final,
                        nombre=nombre_final,
                        categoria=categoria_obj,
                        precio_compra=precio_compra if precio_compra > 0 else None,
                        porcentaje_ganancia=margen,
                        precio=precio_venta,
                        stock_actual=stock_actual,
                        stock_minimo=stock_minimo,
                        activo=True,
                    )
                    if codigo_final:
                        productos_por_codigo[codigo_final] = producto_obj
                    productos_por_nombre[nombre_final.lower()] = producto_obj
                    creados += 1

            except Exception as exc:
                omitidos += 1
                if len(errores) < 10:
                    errores.append(f"Fila {num_fila}: {exc}")

    return JsonResponse({
        "ok": True,
        "creados": creados,
        "actualizados": actualizados,
        "omitidos": omitidos,
        "categorias_creadas": categorias_creadas,
        "errores": errores,
        "mensaje": f"Importación completada: {creados} creados, {actualizados} actualizados.",
    })


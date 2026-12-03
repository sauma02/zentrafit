import csv
import json
import re

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from tienda.entidades import Categoria, ImagenProducto
from tienda.servicios.AdministracionServicio import AdministracionServicio
from tienda.servicios.CategoriaServicio import CategoriaServicio
from tienda.servicios.FacturaServicio import FacturaServicio
from tienda.servicios.InventarioServicio import InventarioServicio
from tienda.servicios.ProductoServicio import ProductoServicio


def _with_cors(request, response):
    origin = request.headers.get("Origin", "")
    if (
        origin in getattr(settings, "CORS_ALLOWED_ORIGINS", [])
        or origin.endswith(".app.github.dev")
        or origin.endswith(".manus.computer")
        or re.match(r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$", origin)
    ):
        response["Access-Control-Allow-Origin"] = origin
        response["Access-Control-Allow-Credentials"] = "true"
        response["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
        response["Access-Control-Allow-Headers"] = "Accept, Content-Type, X-CSRFToken"
        response["Vary"] = "Origin"
    return response


def _admin_only(view):
    def wrapped(request, *args, **kwargs):
        # El dashboard depende de una sesión staff de Django. Un 403 aquí no
        # es un error de React: significa que hay que iniciar sesión en /admin/.
        if request.method == "OPTIONS":
            return _with_cors(request, JsonResponse({}))
        if not request.user.is_authenticated or not request.user.is_staff:
            return _with_cors(request, JsonResponse({"detail": "Debes iniciar sesión como administrador."}, status=403))
        return _with_cors(request, view(request, *args, **kwargs))

    return wrapped


def _body(request):
    try:
        return json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return None


def _stock(variant):
    return InventarioServicio.calcularStock(variant)


def _variant(variant):
    return {
        "id": variant.varianteId,
        "sku": variant.sku,
        "flavor": variant.sabor,
        "size": variant.tamano,
        "unit": variant.unidadMedida,
        "servings": variant.servicios,
        "price": float(variant.precio),
        "active": variant.activo,
        "stock": _stock(variant),
    }


def _product(product, request=None):
    return {
        "id": product.idProducto,
        "name": product.nombre,
        "description": product.descripcion,
        "brand": product.marca,
        "active": product.activo,
        "categoryId": product.categoriaId_id,
        "category": product.categoriaId.nombre,
        "images": [_image(image, request) for image in product.imagenes.all()],
        "variants": [_variant(item) for item in product.variantes.all()],
    }


def _category(category):
    return {
        "id": category.categoriaId,
        "name": category.nombre,
        "description": category.descripcion,
        "active": category.activa,
    }


def _image(image, request=None):
    url = image.archivo.url if image.archivo else None
    return {
        "id": image.idImagen,
        "productId": image.idProducto_id,
        "url": request.build_absolute_uri(url) if request and url else url,
        "isPrimary": image.esPrincipal,
        "order": image.orden,
    }


def _order(order):
    payment = AdministracionServicio.estadoPago(order)
    return {
        "id": order.idPedido,
        "number": order.numeroPedido,
        "customer": f"{order.nombreCliente} {order.apellidoCliente}",
        "email": order.emailContacto,
        "city": order.ciudadEntrega,
        "total": float(order.total),
        "status": "Completado" if order.estado else "Pendiente",
        "paymentStatus": payment.estado if payment else "pendiente",
        "paymentMethod": payment.metodo if payment else "",
        "paymentReference": payment.referencia if payment else "",
        "paymentObservations": payment.observaciones if payment else "",
        "date": order.fechaPedido.isoformat(),
        "items": [
            {"name": detail.nombreProducto, "sku": detail.sku, "quantity": detail.cantidad, "subtotal": float(detail.subTotal)}
            for detail in order.detalles.all()
        ],
    }


@_admin_only
@require_http_methods(["GET", "OPTIONS"])
def overview(request):
    if request.method == "OPTIONS":
        return JsonResponse({})
    summary = AdministracionServicio.resumen()
    return JsonResponse({
        "metrics": {
            "products": len(summary["products"]),
            "variants": len(summary["variants"]),
            "categories": summary["categories"],
            "pendingOrders": summary["pending_orders"],
            "revenue": float(summary["revenue"]),
        },
        "lowStock": summary["low_stock"],
        "orders": [_order(order) for order in summary["orders"]],
    })


@_admin_only
@require_http_methods(["GET", "POST", "OPTIONS"])
@csrf_protect
def categories(request):
    if request.method == "OPTIONS":
        return JsonResponse({})
    if request.method == "GET":
        return JsonResponse({"categories": [_category(item) for item in CategoriaServicio.listaCategorias()]})
    data = _body(request)
    if not data:
        return JsonResponse({"detail": "JSON inválido."}, status=400)
    try:
        category = CategoriaServicio.crearCategoria(data.get("name"), data.get("description", ""), data.get("active", True))
    except ValidationError as error:
        return JsonResponse({"detail": error.messages[0]}, status=400)
    return JsonResponse(_category(category), status=201)


@_admin_only
@require_http_methods(["GET", "POST", "OPTIONS"])
@csrf_protect
def products(request):
    if request.method == "OPTIONS":
        return JsonResponse({})
    if request.method == "GET":
        return JsonResponse({"products": [_product(item, request) for item in ProductoServicio.mostrarTodosLosProductos()]})
    data = _body(request)
    if not data:
        return JsonResponse({"detail": "JSON inválido."}, status=400)
    try:
        category = CategoriaServicio.buscarCategoria(data.get("categoryId"))
        product = ProductoServicio.registrarProductoNuevo(
            categoriaId=category,
            nombre=data.get("name"),
            descripcion=data.get("description", ""),
            marca=data.get("brand"),
            activo=data.get("active", True),
        )
    except Categoria.DoesNotExist:
        return JsonResponse({"detail": "Categoría no encontrada."}, status=404)
    except ValidationError as error:
        return JsonResponse({"detail": error.messages[0]}, status=400)
    except ObjectDoesNotExist:
        return JsonResponse({"detail": "Categoría no encontrada."}, status=404)
    return JsonResponse(_product(product, request), status=201)


@_admin_only
@require_http_methods(["POST", "OPTIONS"])
@csrf_protect
def variants(request):
    if request.method == "OPTIONS":
        return JsonResponse({})
    data = _body(request)
    if not data:
        return JsonResponse({"detail": "JSON inválido."}, status=400)
    try:
        variant = ProductoServicio.nuevaVarianteDeProducto(
            productoId=data.get("productId"),
            sku=data.get("sku"),
            sabor=data.get("flavor", "Sin sabor"),
            tamano=data.get("size"),
            unidadMedida=data.get("unit"),
            precio=data.get("price"),
            servicios=data.get("servings"),
            activo=data.get("active", True),
        )
    except ObjectDoesNotExist:
        return JsonResponse({"detail": "Producto no encontrado."}, status=404)
    except ValidationError as error:
        return JsonResponse({"detail": error.messages[0]}, status=400)
    return JsonResponse(_variant(variant), status=201)


@_admin_only
@require_http_methods(["GET", "POST", "OPTIONS"])
@csrf_protect
def images(request):
    if request.method == "OPTIONS":
        return JsonResponse({})
    if request.method == "GET":
        return JsonResponse({"images": [_image(image, request) for image in ImagenProducto.objects.select_related("idProducto").all()]})
    product_id = request.POST.get("productId")
    archivo = request.FILES.get("archivo")
    # FormData llega en request.FILES; la vista valida transporte y permisos,
    # mientras ProductoServicio conserva las reglas de negocio MVC.
    if not product_id or not archivo:
        return JsonResponse({"detail": "Producto y archivo son obligatorios."}, status=400)
    try:
        orden = int(request.POST.get("order", 0))
        is_primary = request.POST.get("isPrimary", "false").lower() in {"true", "1", "on", "yes"}
        image = ProductoServicio.asociarImagenes(product_id, archivo, is_primary, orden)
    except ObjectDoesNotExist:
        return JsonResponse({"detail": "Producto no encontrado."}, status=404)
    except (ValidationError, ValueError) as error:
        detail = error.messages[0] if isinstance(error, ValidationError) else "El orden no es válido."
        return JsonResponse({"detail": detail}, status=400)
    return JsonResponse(_image(image, request), status=201)


@_admin_only
@require_http_methods(["DELETE", "OPTIONS"])
@csrf_protect
def delete_image(request, image_id):
    if request.method == "OPTIONS":
        return JsonResponse({})
    try:
        ProductoServicio.eliminarImagen(image_id)
    except ObjectDoesNotExist:
        return JsonResponse({"detail": "Imagen no encontrada."}, status=404)
    return JsonResponse({"deleted": True, "id": image_id})


@_admin_only
@require_http_methods(["GET", "POST", "OPTIONS"])
@csrf_protect
def inventory(request):
    if request.method == "OPTIONS":
        return JsonResponse({})
    if request.method == "GET":
        variants = InventarioServicio.listarVariantesConStock()
        return JsonResponse({"inventory": [{"variantId": item.varianteId, "product": item.idProducto.nombre, "sku": item.sku, "stock": _stock(item), "price": float(item.precio)} for item in variants]})
    data = _body(request)
    if not data:
        return JsonResponse({"detail": "JSON inválido."}, status=400)
    try:
        movement = InventarioServicio.registrarMovimiento(
            varianteId=data.get("variantId"),
            tipo=data.get("type"),
            cantidad=data.get("quantity", 0),
            motivo=data.get("reason", "Ajuste administrativo"),
            observaciones=data.get("notes", ""),
        )
    except ObjectDoesNotExist:
        return JsonResponse({"detail": "Variante no encontrada."}, status=404)
    except ValidationError as error:
        return JsonResponse({"detail": error.messages[0]}, status=400)
    return JsonResponse({"id": movement.idMovimientoInventario, "stock": _stock(movement.varianteId)}, status=201)


@_admin_only
@require_http_methods(["GET", "PATCH", "OPTIONS"])
@csrf_protect
def orders(request):
    if request.method == "OPTIONS":
        return JsonResponse({})
    if request.method == "GET":
        return JsonResponse({"orders": [_order(order) for order in AdministracionServicio.listarPedidos()]})
    data = _body(request)
    if not data or not data.get("id"):
        return JsonResponse({"detail": "id es obligatorio."}, status=400)
    try:
        order = AdministracionServicio.actualizarEstadoPedido(data["id"], str(data.get("status", "")).lower() in {"completado", "true", "1"})
    except ObjectDoesNotExist:
        return JsonResponse({"detail": "Pedido no encontrado."}, status=404)
    return JsonResponse(_order(order))


@_admin_only
@require_http_methods(["PATCH", "OPTIONS"])
@csrf_protect
def update_payment(request, order_id):
    if request.method == "OPTIONS":
        return JsonResponse({})
    data = _body(request)
    if not data or not data.get("status"):
        return JsonResponse({"detail": "El estado de pago es obligatorio."}, status=400)
    try:
        order = AdministracionServicio.actualizarEstadoPago(
            order_id,
            data.get("status"),
            data.get("method", ""),
            data.get("reference", ""),
            data.get("observations", ""),
        )
    except ObjectDoesNotExist:
        return JsonResponse({"detail": "Pedido no encontrado."}, status=404)
    except ValueError as error:
        return JsonResponse({"detail": str(error)}, status=400)
    return JsonResponse(_order(order))


@_admin_only
@require_http_methods(["GET", "OPTIONS"])
def sales_report(request):
    if request.method == "OPTIONS":
        return JsonResponse({})
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="zentrafit-reporte-ventas.csv"'
    writer = csv.writer(response)
    writer.writerow(["Pedido", "Fecha", "Cliente", "Correo", "Ciudad", "Estado pedido", "Estado pago", "Método pago", "Referencia", "Total"])
    for order in AdministracionServicio.reporteVentas():
        payment = AdministracionServicio.estadoPago(order)
        writer.writerow([
            order.numeroPedido,
            order.fechaPedido.isoformat(),
            f"{order.nombreCliente} {order.apellidoCliente}",
            order.emailContacto,
            order.ciudadEntrega,
            "Completado" if order.estado else "Pendiente",
            payment.estado if payment else "pendiente",
            payment.metodo if payment else "",
            payment.referencia if payment else "",
            order.total,
        ])
    return response


def _invoice_payload(invoice):
    return {
        "id": invoice.idFactura,
        "number": invoice.numeroFactura,
        "total": float(invoice.total),
        "status": invoice.estado,
        "internalDocument": True,
        "detail": invoice.detalle,
    }


@_admin_only
@require_http_methods(["POST", "OPTIONS"])
@csrf_protect
def generate_invoice(request, order_id):
    if request.method == "OPTIONS":
        return JsonResponse({})
    try:
        invoice = FacturaServicio.generarParaPedido(order_id)
    except ObjectDoesNotExist:
        return JsonResponse({"detail": "Pedido no encontrado."}, status=404)
    return JsonResponse(_invoice_payload(invoice), status=201)


@_admin_only
@require_http_methods(["POST", "OPTIONS"])
@csrf_protect
def send_invoice(request, order_id):
    if request.method == "OPTIONS":
        return JsonResponse({})
    try:
        invoice = FacturaServicio.generarParaPedido(order_id)
    except ObjectDoesNotExist:
        return JsonResponse({"detail": "Pedido no encontrado."}, status=404)
    return JsonResponse({"status": "email_pending", "email": invoice.idPedido.emailContacto}, status=501)


@_admin_only
@require_http_methods(["GET", "OPTIONS"])
def download_invoice(request, order_id):
    if request.method == "OPTIONS":
        return JsonResponse({})
    try:
        invoice = FacturaServicio.generarParaPedido(order_id)
    except ObjectDoesNotExist:
        return JsonResponse({"detail": "Pedido no encontrado."}, status=404)

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    audience = request.GET.get("audience", "client").lower()
    if audience not in {"client", "internal"}:
        return JsonResponse({"detail": "audience debe ser client o internal."}, status=400)
    copy_label = "COPIA PARA CLIENTE" if audience == "client" else "COPIA ADMINISTRATIVA"
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{invoice.numeroFactura}-{audience}.pdf"'
    document = SimpleDocTemplate(response, pagesize=letter, rightMargin=18 * mm, leftMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ZentraTitle", parent=styles["Title"], alignment=TA_CENTER, textColor=colors.HexColor("#77b800")))
    styles.add(ParagraphStyle(name="ZentraRight", parent=styles["Normal"], alignment=TA_RIGHT))
    story = [Paragraph("ZentraFit", styles["ZentraTitle"]), Paragraph(f"{copy_label} — DOCUMENTO NO VALIDADO POR DIAN", styles["ZentraRight"]), Spacer(1, 8)]
    detail = invoice.detalle or {}
    client = detail.get("cliente", {})
    story.append(Table([
        [Paragraph(f"<b>Factura:</b> {invoice.numeroFactura}", styles["Normal"]), Paragraph(f"<b>Pedido:</b> {detail.get('pedido', '')}", styles["Normal"])],
        [Paragraph(f"<b>Cliente:</b> {client.get('nombre', '')}", styles["Normal"]), Paragraph(f"<b>Fecha:</b> {detail.get('fecha', '')[:10]}", styles["Normal"])],
        [Paragraph(f"<b>Correo:</b> {client.get('email', '')}", styles["Normal"]), Paragraph(f"<b>Ciudad:</b> {client.get('ciudad', '')}", styles["Normal"])],
    ], colWidths=[90 * mm, 70 * mm], style=TableStyle([("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#dddddd")), ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#eeeeee")), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("PADDING", (0, 0), (-1, -1), 6)])))
    story.append(Spacer(1, 14))
    rows = [[Paragraph("Producto", styles["Normal"]), Paragraph("SKU", styles["Normal"]), Paragraph("Cant.", styles["ZentraRight"])]]
    for item in detail.get("items", []):
        rows.append([Paragraph(str(item.get("nombre", "")), styles["Normal"]), Paragraph(str(item.get("sku", "")), styles["Normal"]), Paragraph(str(item.get("cantidad", "")), styles["ZentraRight"])])
    rows.append(["", Paragraph("<b>Total del pedido</b>", styles["ZentraRight"]), Paragraph(f"<b>$ {invoice.total}</b>", styles["ZentraRight"])])
    story.append(Table(rows, colWidths=[90 * mm, 40 * mm, 30 * mm], repeatRows=1, style=TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaffb5")), ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#77b800")), ("GRID", (0, 0), (-1, -2), 0.25, colors.HexColor("#dddddd")), ("SPAN", (0, -1), (0, -1)), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("PADDING", (0, 0), (-1, -1), 6)])))
    note = "El valor total corresponde a los productos; el envío ya está incluido en sus precios públicos."
    if audience == "internal":
        note += " Esta copia es para control administrativo de ZentraFit."
    story.extend([Spacer(1, 16), Paragraph(note, styles["Normal"]), Spacer(1, 6), Paragraph(str(detail.get("nota", "Documento interno.")), styles["Normal"])])
    document.build(story)
    return response

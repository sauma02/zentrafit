from decimal import Decimal

from django.utils import timezone

from tienda.entidades import Categoria, Pago, Pedido, Producto
from tienda.entidades.identificadores import generar_id
from tienda.servicios.InventarioServicio import InventarioServicio
from tienda.servicios.ProductoServicio import ProductoServicio


class AdministracionServicio:
    """Consultas agregadas usadas por el dashboard administrativo."""

    @staticmethod
    def resumen():
        products = list(ProductoServicio.mostrarTodosLosProductos())
        variants = [variant for product in products for variant in product.variantes.all()]
        orders = list(Pedido.objects.prefetch_related("detalles").order_by("-fechaPedido")[:8])
        completed_revenue = sum((order.total for order in Pedido.objects.filter(estado=True)), Decimal("0"))
        low_stock = [
            {
                "product": variant.idProducto.nombre,
                "sku": variant.sku,
                "stock": InventarioServicio.calcularStock(variant),
            }
            for variant in variants
            if InventarioServicio.calcularStock(variant) <= 5
        ]
        return {
            "products": products,
            "variants": variants,
            "orders": orders,
            "categories": Categoria.objects.filter(activa=True).count(),
            "pending_orders": Pedido.objects.filter(estado=False).count(),
            "revenue": completed_revenue,
            "low_stock": low_stock,
        }

    @staticmethod
    def listarPedidos():
        return Pedido.objects.prefetch_related("detalles").order_by("-fechaPedido")

    @staticmethod
    def actualizarEstadoPedido(order_id, completed):
        order = Pedido.objects.get(idPedido=order_id)
        order.estado = bool(completed)
        order.save(update_fields=["estado"])
        return order

    @staticmethod
    def estadoPago(pedido):
        pago = pedido.pagos.order_by("-fechaPago").first()
        return pago

    @staticmethod
    def actualizarEstadoPago(order_id, status, method="", reference="", observations=""):
        order = Pedido.objects.get(idPedido=order_id)
        normalized = str(status or "pendiente").lower().strip()
        if normalized not in {"pendiente", "recibido", "rechazado"}:
            raise ValueError("Estado de pago inválido.")
        pago = order.pagos.order_by("-fechaPago").first()
        if not pago:
            pago = Pago(
                idPago=f"PAG##{order.numeroPedido}-{generar_id()}",
                pedidoId=order,
                monto=order.total,
                fechaPago=timezone.now(),
            )
        pago.estado = normalized
        pago.metodo = method or pago.metodo or "Pendiente de definir"
        pago.referencia = reference or pago.referencia or ""
        pago.observaciones = observations or pago.observaciones or ""
        pago.save()
        order.estado = normalized == "recibido"
        order.save(update_fields=["estado"])
        return order

    @staticmethod
    def reporteVentas():
        return Pedido.objects.prefetch_related("detalles", "pagos").order_by("-fechaPedido")

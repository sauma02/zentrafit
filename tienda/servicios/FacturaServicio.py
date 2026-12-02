from decimal import Decimal

from django.db import transaction

from tienda.entidades import Factura, Pedido


class FacturaServicio:
    """Reglas de negocio para documentos internos asociados a pedidos."""

    @staticmethod
    @transaction.atomic
    def generarParaPedido(pedidoId):
        pedido = Pedido.objects.prefetch_related("detalles").get(idPedido=pedidoId)
        factura = Factura.objects.filter(idPedido=pedido).first()
        if factura:
            return factura

        detalle = {
            "pedido": pedido.numeroPedido,
            "fecha": pedido.fechaPedido.isoformat(),
            "cliente": {
                "nombre": f"{pedido.nombreCliente} {pedido.apellidoCliente}",
                "email": pedido.emailContacto,
                "telefono": pedido.telefonoContacto,
                "direccion": pedido.direccionDeEntrega,
                "ciudad": pedido.ciudadEntrega,
            },
            "items": [
                {
                    "nombre": item.nombreProducto,
                    "sku": item.sku,
                    "cantidad": item.cantidad,
                    "precioUnitario": str(item.precioUnitario),
                    "subtotal": str(item.subTotal),
                }
                for item in pedido.detalles.all()
            ],
            "total": str(Decimal(pedido.total)),
            "nota": "Documento interno. No es factura electrónica validada por DIAN.",
        }
        return Factura.objects.create(
            idFactura=f"FAC##{pedido.numeroPedido}",
            numeroFactura=f"ZF-{pedido.numeroPedido}",
            idPedido=pedido,
            total=pedido.total,
            estado="generada",
            detalle=detalle,
        )

    @staticmethod
    def enviarPorCorreo(facturaId):
        """Punto de extensión: el envío real requiere proveedor de correo configurado."""
        return {"status": "email_pending", "invoiceId": facturaId}

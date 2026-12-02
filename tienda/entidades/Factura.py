from django.db import models

from tienda.entidades.identificadores import generar_id


class Factura(models.Model):
    idFactura = models.CharField(primary_key=True, max_length=50)
    numeroFactura = models.CharField(max_length=50, unique=True)
    idPedido = models.OneToOneField(
        "tienda.Pedido",
        db_column="idPedido",
        on_delete=models.PROTECT,
        related_name="factura",
    )
    fechaEmision = models.DateTimeField(auto_now_add=True)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    estado = models.CharField(max_length=30, default="generada")
    detalle = models.JSONField(default=dict)

    class Meta:
        app_label = "tienda"
        ordering = ["-fechaEmision"]

    def __str__(self):
        return self.numeroFactura

"""Carga inicial idempotente del catálogo comercial de ZentraFit.

Uso en la VPS:
    runuser -u zentrafit -- .venv/bin/python manage.py shell < deploy/seed_initial_catalog.py

El script usa los servicios de dominio existentes. El precio es el público del
PDF mayorista; el costo distribuidor no se expone ni se guarda en esta primera
versión porque el modelo actual no tiene un campo privado para ese dato.
"""
from urllib.request import Request, urlopen
from urllib.parse import urljoin
from pathlib import Path
import re

from django.core.files.base import ContentFile
from tienda.entidades import Categoria, Producto, VarianteProducto
from tienda.servicios.CategoriaServicio import CategoriaServicio
from tienda.servicios.InventarioServicio import InventarioServicio
from tienda.servicios.ProductoServicio import ProductoServicio


PRODUCTS = [
    {"brand": "VITANAS", "name": "TITAN BEEF MASS", "category": "Proteínas", "size": "2", "unit": "lb", "price": 60000, "sku": "VIT-TBM-2", "source": "https://vitanas.com.co/producto/titan-beef-mass-x2-libras/", "description": "Hipercalórico a base de proteína de carne aislada e hidrolizada. Presentación de 2 lb. La ficha pública de Vitanas reporta 50 g de proteína, 161 g de carbohidratos, 8,8 g de grasa y 917 kcal por servicio; verificar sabor y etiqueta del lote antes de publicar la tabla completa."},
    {"brand": "VITANAS", "name": "TITAN BEEF MASS", "category": "Proteínas", "size": "5", "unit": "lb", "price": 130000, "sku": "VIT-TBM-5", "source": "https://vitanas.com.co/producto/titan-beef-mass-x2-libras/", "description": "Hipercalórico a base de proteína de carne aislada e hidrolizada. Presentación de 5 lb. La información nutricional debe confirmarse con el empaque de esta presentación y sabor."},
    {"brand": "IRON NUTRITION", "name": "CREATINA MONOHIDRATADA", "category": "Creatina", "size": "100", "unit": "servicios", "price": 130000, "sku": "IRN-CREA-100", "source": "https://tuproteina.com/products/creatina-iron-nutrition-100-servicio", "description": "Creatina monohidratada ultra pura. La ficha comercial consultada reporta 100 servicios y 5 g de creatina monohidratada por porción."},
    {"brand": "SMART MUSCLE", "name": "PROTON GAINER", "category": "Proteínas", "size": "3", "unit": "lb", "price": 97000, "sku": "SM-PROTON-G-3", "source": "https://smartmuscle.com.co/producto/proton-hipercalorica/", "description": "Fórmula hipercalórica con proteínas, carbohidratos, creatina, HMB y omega 3. Presentación de 3 lb. La ficha consultada reporta aproximadamente 53 g de proteína, 862 kcal y 3 g de creatina por porción; revisar sabor y etiqueta."},
    {"brand": "SMART MUSCLE", "name": "PROTON WHEY", "category": "Proteínas", "size": "2", "unit": "lb", "price": 187000, "sku": "SM-PROTON-W-2", "source": "https://smartmuscle.com.co/producto/proton-whey", "image": "deploy/assets/smart-muscle-proton-whey-2lb.webp", "description": "Proteína whey de Smart Muscle. Presentación de 2 lb. La información nutricional exacta depende del sabor y debe validarse con la etiqueta física."},
    {"brand": "PROSCIENCE", "name": "SMART GAINER", "category": "Proteínas", "size": "3", "unit": "lb", "price": 110000, "sku": "PSC-SMART-G-3", "source": "https://proscience.com.co/producto-tag/smart-gainer/", "description": "Ganador de peso para complementar etapas de aumento calórico. Presentación de 3 lb; sabor y tabla nutricional deben confirmarse con la referencia disponible."},
    {"brand": "NUTRAMERICAN", "name": "BIPRO MASS", "category": "Proteínas", "size": "3", "unit": "lb", "price": 249000, "sku": "NTA-BIPRO-M-3", "source": "https://nutramerican.com/producto/bipro_mass", "description": "Proteína de suero con HMB y aminoácidos ramificados. La ficha de Nutramerican reporta 40 g de proteína por dos scoops, 1.000 mg de HMB y 7.000 mg de BCAA; revisar versión y sabor."},
    {"brand": "INSANE LABZ", "name": "CREATINA MONOHIDRATADA", "category": "Creatina", "size": "100", "unit": "servicios", "price": 120000, "sku": "IL-CREA-100", "source": "https://insanelabz.com/products/insane-creatine", "description": "Creatina monohidratada sin sabor de Insane Labz. Presentación de 100 servicios. La composición final debe cotejarse con el empaque recibido."},
    {"brand": "NUTREX", "name": "CREATINE DRIVE", "category": "Creatina", "size": "60", "unit": "servicios", "price": 90000, "sku": "NTR-CD-60", "source": "https://nutrex.com/products/creatine-monohydrate", "image": "https://files.manuscdn.com/search-media/310519663931586864/3duaMXFXik2mfNUr58BhhC/NU95WmVGtDJruVo6gMQjqL.jpg", "description": "Creatina monohidratada micronizada sin sabor. Presentación de 60 servicios; la ficha oficial actual reporta 5 g por porción y 300 g por envase."},
    {"brand": "MUSCLETECH", "name": "PLATINUM CREATINA", "category": "Creatina", "size": "90", "unit": "servicios", "price": 165000, "sku": "MST-PLAT-C-90", "source": "https://www.muscletech.com/products/platinum-100-creatine", "description": "Creatina monohidratada micronizada. La ficha oficial reporta 5 g por scoop y aproximadamente 90 servicios por envase."},
    {"brand": "SMART NUTRITION", "name": "MASS EVOLUTION", "category": "Proteínas", "size": "2", "unit": "lb", "price": 47000, "sku": "SNT-ME-2", "source": "https://smartnutrition.com.co/", "description": "Fórmula hipercalórica Mass Evolution. Presentación de 2 lb; la tabla nutricional depende del sabor y debe confirmarse con el empaque."},
    {"brand": "HEALTHY SPORTS", "name": "CREATINA MONOHIDRATADA", "category": "Creatina", "size": "100", "unit": "servicios", "price": 125000, "sku": "HSP-CREA-100", "source": "https://trendsport.com.co/products/creatina-healthy-sport-100-servicios", "description": "Creatina monohidratada en polvo. La ficha comercial consultada identifica 300 g y 100 servicios; confirmar la etiqueta exacta del proveedor."},
    {"brand": "NUTREX", "name": "WHEY PROTEIN", "category": "Proteínas", "size": "2", "unit": "lb", "price": 210000, "sku": "NTR-WHEY-2", "source": "https://nutrex.com/", "description": "Proteína whey de Nutrex. Presentación de 2 lb; sabor y tabla nutricional exacta deben confirmarse con el lote disponible."},
]

# Lista blanca comercial solicitada por ZentraFit. Las marcas incluidas aquí
# pueden tener productos activos; cualquier otra marca se desactiva al final
# para evitar que una carga parcial deje referencias fuera del alcance.
ALLOWED_BRANDS = {
    re.sub(r"[^A-Z0-9]", "", brand.upper())
    for brand in {
        "INSANE LABZ", "INTEGRALMEDICA", "HEALTHY SPORTS", "NUTRAMERICAN",
        "IRON NUTRITION", "SMART NUTRITION", "MUSCLETECH", "NATURESBEST",
        "NUTREX", "OPTIMUM NUTRITION", "PROSCIENCE", "TNT NUTRITION",
        "SMART MUSCLE", "VITANAS", "MUSCLEMEDS", "DYMATIZE", "FITMAFIA",
        "HARDSUPPS", "DRAGON PHARMA",
    }
}


def get_category(name):
    category = Categoria.objects.filter(nombre__iexact=name).first()
    if category:
        return category
    return CategoriaServicio.crearCategoria(name, f"Productos de la categoría {name}.")


def fetch_image(url):
    local_path = Path.cwd() / url if not Path(url).is_absolute() else Path(url)
    if local_path.is_file():
        data = local_path.read_bytes()
        return data, local_path.suffix.lstrip(".") or "jpg"
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 ZentraFit catalog importer"})
    with urlopen(request, timeout=20) as response:
        content_type = response.headers.get("Content-Type", "")
        data = response.read()
    if not content_type.startswith("image/"):
        match = re.search(rb'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', data, re.I)
        if not match:
            match = re.search(rb'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', data, re.I)
        if not match:
            return None
        image_url = match.group(1).decode("utf-8", "ignore")
        request = Request(image_url, headers={"User-Agent": "Mozilla/5.0 ZentraFit catalog importer"})
        with urlopen(request, timeout=20) as image_response:
            data = image_response.read()
            content_type = image_response.headers.get("Content-Type", "")
    if not content_type.startswith("image/"):
        return None
    extension = "jpg"
    if "png" in content_type:
        extension = "png"
    elif "webp" in content_type:
        extension = "webp"
    return data, extension


for item in PRODUCTS:
    category = get_category(item["category"])
    existing_variant = VarianteProducto.objects.filter(sku=item["sku"]).select_related("idProducto").first()
    product = existing_variant.idProducto if existing_variant else Producto.objects.filter(marca__iexact=item["brand"], nombre__iexact=item["name"]).first()
    if not product:
        product = ProductoServicio.registrarProductoNuevo(category, item["name"], item["description"], item["brand"])
    else:
        ProductoServicio.actualizarProducto(product.idProducto, category, item["name"], item["description"], item["brand"], True)
    variant = existing_variant or VarianteProducto.objects.filter(sku=item["sku"]).first()
    if not variant:
        variant = ProductoServicio.nuevaVarianteDeProducto(product.idProducto, item["sku"], "Sin sabor", item["size"], item["unit"], item["price"])
    else:
        variant = ProductoServicio.actualizarVariante(variant.varianteId, product.idProducto, item["sku"], variant.sabor, item["size"], item["unit"], item["price"], True)
    if InventarioServicio.calcularStock(variant) == 0:
        InventarioServicio.registrarMovimiento(variant.varianteId, "entrada", 99, "Carga inicial de catálogo", "Stock inicial solicitado: 99 unidades.")
    if not product.imagenes.exists():
        image_url = item.get("image")
        try:
            if image_url:
                fetched = fetch_image(image_url)
            else:
                fetched = fetch_image(item["source"])
            if fetched:
                data, extension = fetched
                ProductoServicio.asociarImagenes(product.idProducto, ContentFile(data, name=f"{item['sku'].lower()}.{extension}"), True, 0)
                print(f"Imagen cargada: {item['sku']}")
            else:
                print(f"Imagen pendiente: {item['sku']}")
        except Exception as error:
            print(f"Imagen pendiente: {item['sku']} ({error})")
    print(f"OK {item['sku']} | {item['brand']} {item['name']} | stock={InventarioServicio.calcularStock(variant)}")

# Desactivar referencias fuera de la lista blanca. Esto también limpia de forma
# segura registros históricos como Dimetrix o Healthy America sin borrarlos.
for product in Producto.objects.filter(activo=True):
    normalized_brand = re.sub(r"[^A-Z0-9]", "", (product.marca or "").upper())
    if normalized_brand not in ALLOWED_BRANDS:
        product.activo = False
        product.save(update_fields=["activo"])
        product.variantes.update(activo=False)
        print(f"Desactivada marca fuera de lista: {product.marca} / {product.nombre}")

# La ficha SUPER MAGNESIUM se verificó en Healthy America, marca que no está
# en la lista blanca actual; no debe permanecer publicada bajo Healthy Sports.
ambiguous_variant = VarianteProducto.objects.filter(sku="HSP-SMAG-100").select_related("idProducto").first()
if ambiguous_variant:
    ambiguous_variant.activo = False
    ambiguous_variant.save(update_fields=["activo"])
    ambiguous_variant.idProducto.activo = False
    ambiguous_variant.idProducto.save(update_fields=["activo"])
    print("Desactivada referencia ambigua HSP-SMAG-100 hasta verificar marca final")

print(f"Carga finalizada: {len(PRODUCTS)} referencias procesadas.")

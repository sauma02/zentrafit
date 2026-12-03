import { useEffect, useState } from "react";
import { Link, useRoute } from "wouter";
import { ArrowLeft, ArrowRight, CheckCircle2, ChevronLeft, ChevronRight, Lightbulb, ShoppingBag, Utensils } from "lucide-react";
import { toast } from "sonner";
import { djangoApi, type ProductVariant, type StoreProduct } from "@/lib/djangoApi";

const currency = new Intl.NumberFormat("es-CO", {
  style: "currency",
  currency: "COP",
  maximumFractionDigits: 0,
});

type ProductProfile = {
  benefit: string;
  howTo: string;
  tip: string;
};

export default function ProductDetail() {
  const [, params] = useRoute("/producto/:id");
  const [product, setProduct] = useState<StoreProduct | null>(null);
  const [catalogProducts, setCatalogProducts] = useState<StoreProduct[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [imageIndex, setImageIndex] = useState(0);
  const [selectedVariant, setSelectedVariant] = useState<ProductVariant | null>(null);

  useEffect(() => {
    let cancelled = false;
    djangoApi.getCatalog()
      .then((catalog) => {
        if (cancelled) return;
        setCatalogProducts(catalog.products);
        const found = catalog.products.find((item) => item.id === decodeURIComponent(params?.id ?? ""));
        if (!found) {
          setError("No encontramos este producto.");
          return;
        }
        setProduct(found);
        setSelectedVariant(found.variants.find((variant) => variant.active) ?? found.variants[0] ?? null);
      })
      .catch((reason: Error) => {
        if (!cancelled) setError(reason.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, [params?.id]);

  if (loading) return <div className="flex min-h-screen items-center justify-center bg-[#f7f7f3] text-sm text-black/50">Cargando producto...</div>;
  if (error || !product) return <div className="flex min-h-screen flex-col items-center justify-center bg-[#f7f7f3] px-6 text-center"><p className="section-kicker">Catálogo ZentraFit</p><h1 className="font-display mt-4 text-4xl font-black uppercase">{error || "Producto no disponible"}</h1><Link href="/" className="mt-8 inline-flex items-center gap-2 rounded-full bg-[#0a0a0a] px-6 py-4 text-xs font-black uppercase tracking-[.14em] text-white"><ArrowLeft size={16} /> Volver al catálogo</Link></div>;

  const images = product.images.length ? product.images : product.imageUrl ? [product.imageUrl] : [];
  const profile = profileFor(product);
  const recommendedProducts = catalogProducts
    .filter((item) => item.id !== product.id && (item.category === product.category || item.brand === product.brand))
    .slice(0, 8);
  const description = cleanDescription(product.description);
  const variantImageIndex = (variant: ProductVariant) => {
    const variantIndex = product.variants.findIndex((item) => item.id === variant.id);
    return images.length >= product.variants.length && variantIndex >= 0 ? variantIndex : 0;
  };
  const goPrevious = () => setImageIndex((current) => (current - 1 + images.length) % images.length);
  const goNext = () => setImageIndex((current) => (current + 1) % images.length);
  const selectVariant = (variant: ProductVariant) => {
    setSelectedVariant(variant);
    setImageIndex(images.length ? variantImageIndex(variant) : 0);
  };
  const addToCart = async () => {
    if (!selectedVariant) return;
    if (djangoApi.previewMode || !djangoApi.isConfigured) {
      toast.info("Configura la conexión con Django para activar pedidos reales.");
      return;
    }
    try {
      await djangoApi.addCartItem(selectedVariant.id);
      toast.success(`${product.name} añadido al carrito.`);
    } catch (reason) {
      toast.error(reason instanceof Error ? reason.message : "No fue posible añadir el producto.");
    }
  };

  return <main className="min-h-screen bg-[#f7f7f3] text-[#0a0a0a]">
    <header className="border-b border-black/10 bg-[#f7f7f3]/90 px-5 py-5 backdrop-blur-xl lg:px-10"><div className="mx-auto flex max-w-[1320px] items-center justify-between"><Link href="/" className="inline-flex items-center gap-2 text-xs font-black uppercase tracking-[.14em] text-black/60 hover:text-black"><ArrowLeft size={16} /> Volver al catálogo</Link><Link href="/" className="font-display text-lg font-black tracking-[-.05em]">Zentra<span className="text-[#70a900]">Fit</span></Link></div></header>
    <section className="mx-auto grid max-w-[1320px] gap-10 px-5 py-12 lg:grid-cols-[1.05fr_.95fr] lg:gap-20 lg:px-10 lg:py-20">
      <div>
        <div className="product-art relative flex h-[min(72vw,540px)] items-center justify-center rounded-[28px] shadow-[0_22px_55px_rgba(10,10,10,.12)]">
          <div className="product-art-grid" /><span className="product-art-label">{product.category}</span><span className="product-art-symbol">{product.brand.slice(0, 1)}</span><div className="product-art-shine" />
          {images.length ? <button type="button" aria-label={`Ampliar imagen de ${product.name}`} onClick={() => setImageIndex(selectedVariant ? variantImageIndex(selectedVariant) : 0)} className="relative z-10 flex h-full w-full cursor-zoom-in items-center justify-center"><img src={images[imageIndex] ?? images[0]} alt={`${product.name} — imagen ${imageIndex + 1}`} className="max-h-full max-w-full object-contain p-8 sm:p-14 drop-shadow-[0_18px_25px_rgba(0,0,0,.38)]" /></button> : <p className="relative z-10 font-display text-8xl font-black italic text-[#a2ff00]/70">{product.brand.slice(0, 1)}</p>}
          {images.length > 1 && <><button type="button" aria-label="Imagen anterior" onClick={goPrevious} className="absolute left-4 top-1/2 z-20 flex h-11 w-11 -translate-y-1/2 items-center justify-center rounded-full bg-black/55 text-white hover:bg-[#a2ff00] hover:text-black"><ChevronLeft /></button><button type="button" aria-label="Siguiente imagen" onClick={goNext} className="absolute right-4 top-1/2 z-20 flex h-11 w-11 -translate-y-1/2 items-center justify-center rounded-full bg-black/55 text-white hover:bg-[#a2ff00] hover:text-black"><ChevronRight /></button></>}
        </div>
        <p className="mt-3 text-center text-[10px] font-black uppercase tracking-[.16em] text-black/35">Toca la imagen para verla centrada</p>
        {images.length > 1 && <div className="mt-4 flex gap-3 overflow-x-auto">{images.map((image, index) => <button key={image} type="button" onClick={() => setImageIndex(index)} className={`h-20 w-20 shrink-0 overflow-hidden rounded-2xl border-2 bg-[#161616] p-1 ${index === imageIndex ? "border-[#a2ff00]" : "border-transparent"}`}><img src={image} alt={`${product.name} miniatura ${index + 1}`} className="h-full w-full object-contain" /></button>)}</div>}
      </div>
      <div className="flex flex-col justify-center"><p className="section-kicker">{product.brand} · {product.category}</p><h1 className="font-display mt-5 text-5xl font-black uppercase leading-[.88] tracking-[-.06em] sm:text-7xl">{product.name}</h1><p className="mt-7 max-w-xl text-base leading-7 text-black/60">{description}</p>
        <div className="mt-8 grid gap-3 sm:grid-cols-3"><InfoCard icon={<CheckCircle2 size={17} />} title="¿Para qué sirve?" text={profile.benefit} /><InfoCard icon={<Utensils size={17} />} title="¿Cómo se toma?" text={profile.howTo} /><InfoCard icon={<Lightbulb size={17} />} title="Consejo ZentraFit" text={profile.tip} /></div>
        {product.variants.length > 1 && <div className="mt-8"><p className="text-[10px] font-black uppercase tracking-[.16em] text-black/45">Presentación</p><div className="mt-3 flex flex-wrap gap-2">{product.variants.map((variant) => <button key={variant.id} type="button" onClick={() => selectVariant(variant)} className={`rounded-full border px-4 py-3 text-xs font-bold ${selectedVariant?.id === variant.id ? "border-black bg-black text-white" : "border-black/15 bg-white hover:border-black/40"}`}>{variant.size} {variant.unit} · {variant.flavor}</button>)}</div></div>}
        {selectedVariant && <div className="mt-10 border-t border-black/10 pt-6"><p className="text-sm text-black/50">{selectedVariant.size} {selectedVariant.unit} · {selectedVariant.flavor}</p><p className="mt-2 text-3xl font-black">{currency.format(selectedVariant.price)}</p><p className="mt-2 text-sm text-black/50">{selectedVariant.servings ? `${selectedVariant.servings} servicios por presentación` : "Porciones: revisa la etiqueta de esta presentación"}</p><button type="button" onClick={addToCart} className="mt-6 inline-flex h-14 w-full items-center justify-center gap-3 rounded-full bg-[#0a0a0a] text-xs font-black uppercase tracking-[.14em] text-white transition hover:bg-[#a2ff00] hover:text-black sm:w-auto sm:px-8"><ShoppingBag size={17} /> Añadir al carrito</button></div>}
      </div>
    </section>
    {recommendedProducts.length > 0 && <section className="border-t border-black/10 bg-white/45 px-5 py-16 lg:px-10 lg:py-20"><div className="mx-auto max-w-[1320px]"><div className="flex items-end justify-between gap-5"><div><p className="section-kicker">También puede interesarte</p><h2 className="font-display mt-3 text-4xl font-black uppercase leading-[.9] tracking-[-.05em] sm:text-6xl">Completa tu<br /><span className="text-[#70a900]">objetivo.</span></h2></div><span className="hidden text-xs font-bold text-black/40 sm:block">Desliza para explorar →</span></div><div className="mt-8 flex snap-x gap-4 overflow-x-auto pb-4">{recommendedProducts.map((item) => <RecommendedCard key={item.id} product={item} />)}</div></div></section>}
  </main>;
}

function RecommendedCard({ product }: { product: StoreProduct }) {
  const image = product.images[0] ?? product.imageUrl;
  const variant = product.variants.find((item) => item.active) ?? product.variants[0];
  return <article className="w-[250px] shrink-0 snap-start overflow-hidden rounded-[24px] border border-black/10 bg-[#f7f7f3] shadow-[0_12px_30px_rgba(10,10,10,.06)] sm:w-[280px]"><Link href={`/producto/${encodeURIComponent(product.id)}`} className="block"><div className="product-art relative h-56"><div className="product-art-grid" />{image ? <div className="flex h-full items-center justify-center"><img src={image} alt={product.name} className="product-art-image" /></div> : <span className="relative z-10 m-auto font-display text-6xl font-black italic text-[#a2ff00]/70">{product.brand.slice(0, 1)}</span>}<span className="product-art-label">{product.category}</span><div className="product-art-shine" /></div><div className="p-5"><p className="text-[10px] font-black uppercase tracking-[.14em] text-black/40">{product.brand}</p><h3 className="mt-2 line-clamp-2 font-display text-xl font-black uppercase leading-[.95]">{product.name}</h3><div className="mt-4 flex items-center justify-between gap-3"><span className="text-sm font-black">{variant ? currency.format(variant.price) : "Consultar"}</span><span className="inline-flex items-center gap-1 text-[10px] font-black uppercase tracking-[.1em] text-[#6b9e00]">Ver producto <ArrowRight size={13} /></span></div></div></Link></article>;
}

function InfoCard({ icon, title, text }: { icon: React.ReactNode; title: string; text: string }) {
  return <div className="rounded-2xl border border-black/10 bg-white/75 p-4 shadow-[0_8px_25px_rgba(10,10,10,.04)]"><div className="flex items-center gap-2 text-[#6b9e00]">{icon}<p className="text-[10px] font-black uppercase tracking-[.12em] text-black/65">{title}</p></div><p className="mt-2 text-xs leading-5 text-black/55">{text}</p></div>;
}

function cleanDescription(description: string) {
  return description
    .replace(/\s*(revisar|confirmar|debe validarse|sujeto a disponibilidad)[^.!?]*[.!]?/gi, "")
    .replace(/\s+/g, " ")
    .trim();
}

function profileFor(product: StoreProduct): ProductProfile {
  const text = `${product.name} ${product.category} ${product.description}`.toLowerCase();
  if (/creatin/.test(text)) return { benefit: "⚡ Aporta creatina monohidratada para acompañar fuerza, potencia y rendimiento en entrenamientos constantes.", howTo: "🥤 Mezcla la porción indicada en la etiqueta con agua. La constancia diaria importa más que tomarla solo los días de entrenamiento.", tip: "💧 Mantén una buena hidratación y combina el suplemento con alimentación y entrenamiento bien estructurados." };
  if (/pre-entreno|nitro|radical/.test(text)) return { benefit: "🔥 Está pensado para acompañar sesiones exigentes y ayudarte a llegar con más enfoque al entrenamiento.", howTo: "🥤 Disuelve la porción indicada por el fabricante antes de entrenar. Evita combinarlo con otros productos estimulantes.", tip: "⏱️ Empieza siempre con la porción de la etiqueta y observa cómo responde tu cuerpo, especialmente si contiene cafeína." };
  if (/gainer|mass|gainz|hipercal/.test(text)) return { benefit: "💪 Suma proteína y energía a la dieta cuando buscas apoyar una etapa de aumento de peso o masa muscular.", howTo: "🥛 Mezcla la porción indicada en agua o leche, según tu objetivo calórico y las instrucciones del envase.", tip: "🍽️ Úsalo para complementar tus comidas; no reemplaza una alimentación completa ni el descanso." };
  if (/snack|oat|cake|pancake/.test(text)) return { benefit: "🥞 Convierte una preparación cotidiana en una opción práctica para sumar proteína o energía durante el día.", howTo: "🍳 Sigue las instrucciones de preparación del empaque y ajusta la textura con líquido poco a poco.", tip: "✨ Combínalo con fruta, yogur o una fuente de proteína para una merienda más completa." };
  if (/amino/.test(text)) return { benefit: "💧 Acompaña la hidratación y el aporte de aminoácidos alrededor de tus sesiones de entrenamiento.", howTo: "🥤 Disuelve la porción indicada en agua y úsala durante el día o alrededor del entrenamiento, según la etiqueta.", tip: "🎯 Prioriza primero una dieta suficiente en proteína; este producto funciona como complemento." };
  if (/vegan|plant/.test(text)) return { benefit: "🌱 Ofrece una alternativa de origen vegetal para complementar el aporte diario de proteína.", howTo: "🥤 Mezcla la porción indicada en agua, bebida vegetal o la preparación que recomiende el fabricante.", tip: "🔎 Revisa la etiqueta para conocer el perfil de aminoácidos y el sabor específico de tu presentación." };
  if (/beef|carne/.test(text)) return { benefit: "🥩 Complementa el consumo de proteína con una fórmula basada en proteína de carne.", howTo: "🥤 Prepara la porción indicada por el fabricante y úsala como apoyo dentro de tu plan de alimentación.", tip: "📌 Verifica siempre ingredientes y alérgenos de la presentación elegida antes de consumir." };
  return { benefit: "🏋️ Complementa tu alimentación y recuperación con una opción práctica para acompañar tus objetivos deportivos.", howTo: "🥤 Usa la porción indicada en la etiqueta y mézclala según las instrucciones de esta presentación.", tip: "✅ La mejor estrategia combina producto, alimentación suficiente, entrenamiento progresivo y descanso." };
}

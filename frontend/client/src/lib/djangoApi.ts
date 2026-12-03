import { debugLog } from "./debugLogger";

export type ProductVariant = {
  id: string;
  sku: string;
  flavor: string;
  size: string;
  unit: string;
  servings?: number | null;
  price: number;
  active: boolean;
};

export type StoreProduct = {
  id: string;
  name: string;
  description: string;
  brand: string;
  category: string;
  imageUrl?: string;
  images: string[];
  variants: ProductVariant[];
};

export type CatalogResponse = {
  products: StoreProduct[];
  categories: string[];
  source: "django-json" | "django-legacy-html" | "preview";
  warning?: string;
};

// La URL del backend vive en .env.local; si apunta al puerto incorrecto,
// el navegador reportará "Failed to fetch" aunque React compile bien.
const baseUrl = (import.meta.env.VITE_DJANGO_BASE_URL ?? "").replace(/\/$/, "");
const catalogEndpoint = import.meta.env.VITE_CATALOG_ENDPOINT?.trim() || "/api/catalog/";
let csrfToken = "";

export const djangoApi = {
  isConfigured: Boolean(baseUrl),
  baseUrl,
  previewMode: import.meta.env.VITE_PREVIEW_MODE !== "false",

  async getCatalog(): Promise<CatalogResponse> {
    debugLog("info", "Cargando catálogo", { endpoint: catalogEndpoint, configured: Boolean(baseUrl), previewMode: this.previewMode });
    if (!baseUrl) {
      if (this.previewMode) {
        return { products: previewProducts, categories: Array.from(new Set(previewProducts.map((product) => product.category))), source: "preview" };
      }
      const error = new Error("VITE_DJANGO_BASE_URL no está configurada.");
      debugLog("error", error.message);
      throw error;
    }

    if (catalogEndpoint) {
      const response = await fetch(joinUrl(baseUrl, catalogEndpoint), {
        credentials: "include",
        headers: { Accept: "application/json" },
      });
      debugLog(response.ok ? "success" : "error", "Respuesta del catálogo", { status: response.status, url: response.url });
      if (!response.ok) throw new Error(`El endpoint de catálogo respondió ${response.status}.`);
      const payload = await response.json();
      return { products: normalizeJsonCatalog(payload), categories: normalizeCatalogCategories(payload), source: "django-json" };
    }

    // Compatibility adapter for the current repository, which serves catalogo.html at `/`.
    const response = await fetch(`${baseUrl}/`, { credentials: "include" });
    debugLog(response.ok ? "success" : "error", "Respuesta del catálogo HTML", { status: response.status, url: response.url });
    if (!response.ok) throw new Error(`Django respondió ${response.status} al cargar el catálogo.`);
    const html = await response.text();
    const products = parseLegacyCatalog(html);
    return {
      products,
      categories: Array.from(new Set(products.map((product) => product.category))),
      source: "django-legacy-html",
      warning: "El backend actual expone HTML, no una API JSON. Conecta VITE_CATALOG_ENDPOINT cuando exista.",
    };
  },

  async getCart() {
    return requestJson<{ lines: Array<{ variantId: string; quantity: number }>; total: number; count: number }>("/api/cart/");
  },

  async addCartItem(variantId: string, quantity = 1) {
    await ensureCsrf();
    return requestJson("/api/cart/", { method: "POST", body: JSON.stringify({ variantId, quantity }) });
  },

  async updateCartItem(variantId: string, quantity: number) {
    await ensureCsrf();
    return requestJson("/api/cart/", { method: "PATCH", body: JSON.stringify({ variantId, quantity }) });
  },

  async removeCartItem(variantId?: string) {
    await ensureCsrf();
    return requestJson("/api/cart/", { method: "DELETE", body: JSON.stringify({ variantId }) });
  },

  async createOrder(payload: Record<string, string>) {
    await ensureCsrf();
    return requestJson<{ orderNumber: string; total: number }>("/api/orders/", { method: "POST", body: JSON.stringify(payload) });
  },

  async getAdminOverview() { return adminRequest<AdminOverview>("/api/admin/overview/"); },
  async getAdminProducts() { return adminRequest<{ products: AdminProduct[] }>("/api/admin/products/"); },
  async getAdminCategories() { return adminRequest<{ categories: AdminCategory[] }>("/api/admin/categories/"); },
  async getAdminInventory() { return adminRequest<{ inventory: AdminInventory[] }>("/api/admin/inventory/"); },
  async getAdminOrders() { return adminRequest<{ orders: AdminOrder[] }>("/api/admin/orders/"); },
  async updateAdminPayment(orderId: string, payload: { status: string; method?: string; reference?: string; observations?: string }) {
    return adminRequest<AdminOrder>(`/api/admin/orders/${encodeURIComponent(orderId)}/payment/`, { method: "PATCH", body: JSON.stringify(payload) });
  },
  async downloadAdminSalesReport() {
    await ensureCsrf();
    const response = await fetch(joinUrl(baseUrl, "/api/admin/sales-report/"), { credentials: "include", headers: { Accept: "text/csv" } });
    if (!response.ok) throw new Error(`Django respondió ${response.status}.`);
    const blob = await response.blob();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "zentrafit-reporte-ventas.csv";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(link.href);
  },
  async generateAdminInvoice(orderId: string) {
    return adminRequest<{ id: string; number: string; total: number; status: string; internalDocument: boolean }>(`/api/admin/orders/${encodeURIComponent(orderId)}/invoice/`, { method: "POST", body: JSON.stringify({}) });
  },
  async sendAdminInvoice(orderId: string) {
    return adminRequest<{ status: string; email: string }>(`/api/admin/orders/${encodeURIComponent(orderId)}/invoice/send/`, { method: "POST", body: JSON.stringify({}) });
  },
  async downloadAdminInvoice(orderId: string, audience: "client" | "internal" = "client") {
    await ensureCsrf();
    const url = joinUrl(baseUrl, `/api/admin/orders/${encodeURIComponent(orderId)}/invoice/download/?audience=${audience}`);
    const response = await fetch(url, { credentials: "include", headers: { Accept: "application/pdf" } });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.detail || `Django respondió ${response.status}.`);
    }
    const blob = await response.blob();
    const contentDisposition = response.headers.get("Content-Disposition") || "";
    const filename = contentDisposition.match(/filename="?([^";]+)"?/i)?.[1] || `factura-${audience}-${orderId}.pdf`;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(link.href);
  },
  async createAdminCategory(payload: Record<string, unknown>) { return adminRequest("/api/admin/categories/", { method: "POST", body: JSON.stringify(payload) }); },
  async createAdminProduct(payload: Record<string, unknown>) { return adminRequest("/api/admin/products/", { method: "POST", body: JSON.stringify(payload) }); },
  async createAdminVariant(payload: Record<string, unknown>) { return adminRequest("/api/admin/variants/", { method: "POST", body: JSON.stringify(payload) }); },
  async uploadAdminImage(formData: FormData) {
    await ensureCsrf();
    const url = joinUrl(baseUrl, "/api/admin/images/");
    const response = await fetch(url, {
      method: "POST",
      credentials: "include",
      body: formData,
      headers: { Accept: "application/json", "X-CSRFToken": csrfToken || getCookie("csrftoken") },
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || `Django respondió ${response.status}.`);
    return payload;
  },
  async deleteAdminImage(imageId: string) {
    await ensureCsrf();
    return adminRequest<{ deleted: boolean; id: string }>(`/api/admin/images/${encodeURIComponent(imageId)}/`, { method: "DELETE" });
  },
  async createInventoryMovement(payload: Record<string, unknown>) { return adminRequest("/api/admin/inventory/", { method: "POST", body: JSON.stringify(payload) }); },
};

export type AdminCategory = { id: string; name: string; description: string; active: boolean };
export type AdminImage = { id: string; productId: string; url: string; isPrimary: boolean; order: number };
export type AdminProduct = { id: string; name: string; description: string; brand: string; active: boolean; categoryId: string; category: string; images: AdminImage[]; variants: Array<ProductVariant & { stock: number }> };
export type AdminInventory = { variantId: string; product: string; sku: string; stock: number; price: number };
export type AdminOrder = { id: string; number: string; customer: string; email: string; city: string; total: number; status: string; paymentStatus: "pendiente" | "recibido" | "rechazado"; paymentMethod: string; paymentReference: string; paymentObservations: string; date: string; items: Array<{ name: string; sku: string; quantity: number; subtotal: number }> };
export type AdminOverview = { metrics: { products: number; variants: number; categories: number; pendingOrders: number; revenue: number }; lowStock: Array<{ product: string; sku: string; stock: number }>; orders: Array<{ number: string; customer: string; total: number; status: string; date: string }> };

function joinUrl(origin: string, path: string) {
  return `${origin}/${path.replace(/^\//, "")}`;
}

async function ensureCsrf() {
  // Django exige esta cookie antes de cualquier POST/PATCH/DELETE protegido.
  // Si falla, revisar CORS, CSRF_TRUSTED_ORIGINS y que ambos puertos estén activos.
  if (!baseUrl) return;
  const url = joinUrl(baseUrl, "/api/csrf/");
  try {
    const response = await fetch(url, { credentials: "include" });
    const payload = await response.json().catch(() => ({}));
    csrfToken = payload.csrfToken ?? getCookie("csrftoken");
    debugLog(response.ok ? "success" : "error", "Token CSRF solicitado", { status: response.status, tokenReceived: Boolean(csrfToken), url });
    if (!response.ok) throw new Error(`CSRF respondió ${response.status}.`);
  } catch (error) {
    debugLog("error", "No se pudo solicitar el token CSRF", { url, error });
    throw error;
  }
}

async function requestJson<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const method = init.method ?? "GET";
  const url = joinUrl(baseUrl, path);
  debugLog("info", "Solicitud API", { method, path, url });
  try {
    const response = await fetch(url, {
      credentials: "include",
      ...init,
      headers: {
        Accept: "application/json",
        ...(init.method && init.method !== "GET" ? { "Content-Type": "application/json", "X-CSRFToken": csrfToken || getCookie("csrftoken") } : {}),
        ...(init.headers ?? {}),
      },
    });
    const payload = await response.json().catch(() => ({}));
    debugLog(response.ok ? "success" : "error", "Respuesta API", { method, path, status: response.status, detail: payload.detail });
    if (!response.ok) throw new Error(payload.detail || `Django respondió ${response.status}.`);
    return payload as T;
  } catch (error) {
    debugLog("error", "Error de red o API", { method, path, url, error });
    throw error;
  }
}

async function adminRequest<T = unknown>(path: string, init: RequestInit = {}) {
  // Todas las acciones del dashboard pasan por esta puerta: sesión staff + CSRF.
  await ensureCsrf();
  return requestJson<T>(path, init);
}

function getCookie(name: string) {
  return document.cookie.split("; ").find((part) => part.startsWith(`${name}=`))?.split("=")[1] ?? "";
}

function normalizeJsonCatalog(payload: unknown): StoreProduct[] {
  // Este adaptador permite que el frontend tolere nombres JSON antiguos y el
  // formato actual del catálogo sin inventar productos ni precios.
  const rawProducts = Array.isArray(payload)
    ? payload
    : isRecord(payload) && Array.isArray(payload.products)
      ? payload.products
      : [];

  return rawProducts.map((raw, index) => {
    const item = isRecord(raw) ? raw : {};
    const rawVariants = Array.isArray(item.variants) ? item.variants : Array.isArray(item.variantes) ? item.variantes : [];
    return {
      id: stringValue(item.id ?? item.idProducto, `product-${index}`),
      name: stringValue(item.name ?? item.nombre, "Producto ZentraFit"),
      description: stringValue(item.description ?? item.descripcion, "Suplementación para acompañar tus objetivos."),
      brand: stringValue(item.brand ?? item.marca, "ZentraFit"),
      category: stringValue(item.category ?? item.categoria?.nombre ?? item.categoria, "Rendimiento"),
      imageUrl: stringValue(item.imageUrl ?? item.imagen, "") || undefined,
      images: Array.isArray(item.images)
        ? item.images.filter((image): image is string => typeof image === "string" && image.length > 0)
        : [],
      variants: rawVariants.map((rawVariant, variantIndex) => {
        const variant = isRecord(rawVariant) ? rawVariant : {};
        return {
          id: stringValue(variant.id ?? variant.varianteId, `${index}-${variantIndex}`),
          sku: stringValue(variant.sku, "SKU pendiente"),
          flavor: stringValue(variant.flavor ?? variant.sabor, "Sin sabor"),
          size: stringValue(variant.size ?? variant.tamano, "Presentación estándar"),
          unit: stringValue(variant.unit ?? variant.unidadMedida, "unidad"),
          servings: variant.servings == null ? null : numberValue(variant.servings),
          price: numberValue(variant.price ?? variant.precio),
          active: Boolean(variant.active ?? variant.activo ?? true),
        };
      }),
    };
  });
}

function normalizeCatalogCategories(payload: unknown) {
  const productCategories = normalizeJsonCatalog(payload).map((product) => product.category);
  const backendCategories = isRecord(payload) && Array.isArray(payload.categories)
    ? payload.categories.filter((category): category is string => typeof category === "string")
    : [];
  return Array.from(new Set([...backendCategories, ...productCategories].map((category) => category.trim()).filter(Boolean)));
}

function parseLegacyCatalog(html: string): StoreProduct[] {
  const document = new DOMParser().parseFromString(html, "text/html");
  return Array.from(document.querySelectorAll(".card"))
    .filter((card) => card.querySelector(".marca"))
    .map((card, productIndex) => {
      const name = card.querySelector("h3")?.textContent?.trim() || "Producto ZentraFit";
      const category = card.querySelector("h2")?.textContent?.replace(/^Categoria:\s*/i, "").trim() || "Rendimiento";
      const brand = card.querySelector(".marca")?.textContent?.trim() || "ZentraFit";
      const description = card.querySelector("p")?.textContent?.trim() || "Suplementación para acompañar tus objetivos.";
      const variants = Array.from(card.querySelectorAll(".variante-box")).map((box, variantIndex) => {
        const link = box.querySelector<HTMLAnchorElement>('a[href*="/carrito/add/"]');
        const variantId = link?.href.match(/\/carrito\/add\/([^/]+)\/?$/)?.[1] ?? `${productIndex}-${variantIndex}`;
        const text = box.textContent?.replace(/\s+/g, " ").trim() ?? "";
        return {
          id: decodeURIComponent(variantId),
          sku: extractAfter(text, "SKU:", "SKU pendiente"),
          flavor: extractAfter(text, "Sabor:", "Sin sabor"),
          size: extractAfter(text, "Tamaño:", "Presentación estándar"),
          unit: extractAfter(text, "Medida:", "unidad"),
          price: numberValue(text.match(/\$([\d.,]+)/)?.[1]),
          active: true,
        };
      });
      return { id: `legacy-${productIndex}`, name, description, brand, category, images: [], variants };
    });
}

function extractAfter(text: string, label: string, fallback: string) {
  const match = text.match(new RegExp(`${label}\\s*([^|]+)`));
  return match?.[1]?.trim() || fallback;
}

function stringValue(value: unknown, fallback: string) {
  return typeof value === "string" || typeof value === "number" ? String(value) : fallback;
}

function numberValue(value: unknown) {
  if (typeof value === "number") return value;
  const parsed = Number(String(value ?? "0").replace(/[^\d.-]/g, ""));
  return Number.isFinite(parsed) ? parsed : 0;
}

function isRecord(value: unknown): value is Record<string, any> {
  return typeof value === "object" && value !== null;
}

// Preview data is the single product present in the repository's SQLite seed.
const previewProducts: StoreProduct[] = [
  {
    id: "1",
    name: "Creatina Monohidratada Nutrex",
    description: "Creatina monohidratada Nutrex de 300 g para acompañar fuerza, potencia y consistencia.",
    brand: "Nutrex",
    category: "Creatina",
    images: [],
    variants: [
      {
        id: "1",
        sku: "1234567",
        flavor: "Sin sabor",
        size: "300",
        unit: "g",
        price: 90000,
        active: true,
      },
    ],
  },
];

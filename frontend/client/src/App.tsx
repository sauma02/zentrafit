import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { Route, Switch } from "wouter";
import { MessageCircle } from "lucide-react";
import ErrorBoundary from "./components/ErrorBoundary";
import { ThemeProvider } from "./contexts/ThemeContext";
import Home from "./pages/Home";
import NotFound from "./pages/NotFound";
import AdminDashboard from "./pages/AdminDashboard";
import ProductDetail from "./pages/ProductDetail";
import DebugPanel from "./components/DebugPanel";
import { installGlobalDebugHandlers } from "./lib/debugLogger";

installGlobalDebugHandlers();

const whatsappNumber = String(import.meta.env.VITE_WHATSAPP_NUMBER ?? "").replace(/\D/g, "");
const whatsappUrl = whatsappNumber
  ? `https://wa.me/${whatsappNumber}?text=${encodeURIComponent("Hola, quiero recibir asesoría de ZentraFit.")}`
  : "";

function Router() {
  return (
    <Switch>
      <Route path="/" component={Home} />
      <Route path="/producto/:id" component={ProductDetail} />
      <Route path="/admin-dashboard" component={AdminDashboard} />
      <Route path="/404" component={NotFound} />
      <Route component={NotFound} />
    </Switch>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <ThemeProvider defaultTheme="light">
        <TooltipProvider>
          <Toaster position="top-right" />
          <Router />
          {whatsappUrl && (
            <a
              href={whatsappUrl}
              target="_blank"
              rel="noreferrer"
              aria-label="Contáctanos por WhatsApp"
              className="fixed bottom-5 right-5 z-40 inline-flex h-14 items-center gap-2 rounded-full bg-[#25D366] px-5 text-sm font-black text-white shadow-[0_12px_30px_rgba(37,211,102,.35)] transition hover:-translate-y-1 hover:bg-[#20bd5a] active:scale-95"
            >
              <MessageCircle size={21} fill="currentColor" />
              <span>Contáctanos</span>
            </a>
          )}
          <DebugPanel />
        </TooltipProvider>
      </ThemeProvider>
    </ErrorBoundary>
  );
}

import { useCallback, useEffect, useState } from "react";
import { Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "./api";
import { Chargement } from "./components/ui";
import { AppCtx } from "./contexte";
import type { Moi } from "./types";
import Auth from "./pages/Auth";
import Maisons from "./pages/Maisons";
import EspaceMaison from "./pages/EspaceMaison";

export default function App() {
  const [moi, setMoi] = useState<Moi | null>(null);
  const [pret, setPret] = useState(false);
  const nav = useNavigate();

  const recharger = useCallback(async () => {
    try {
      setMoi(await api.get<Moi>("/moi"));
    } catch {
      setMoi(null);
    } finally {
      setPret(true);
    }
  }, []);

  useEffect(() => {
    recharger();
    const k = () => { setMoi(null); nav("/connexion"); };
    window.addEventListener("pf-deconnecte", k);
    return () => window.removeEventListener("pf-deconnecte", k);
  }, [recharger, nav]);

  if (!pret) return <Chargement />;
  return (
    <AppCtx.Provider value={{ moi, recharger }}>
      <Routes>
        <Route path="/connexion" element={moi ? <Navigate to="/" /> : <Auth mode="connexion" />} />
        <Route path="/inscription" element={moi ? <Navigate to="/" /> : <Auth mode="inscription" />} />
        <Route path="/" element={moi ? <Maisons /> : <Navigate to="/connexion" />} />
        <Route path="/m/:mid/*" element={moi ? <EspaceMaison /> : <Navigate to="/connexion" />} />
        <Route path="*" element={<Navigate to="/" />} />
      </Routes>
    </AppCtx.Provider>
  );
}

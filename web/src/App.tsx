import { useCallback, useEffect, useState } from "react";
import { Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "./api";
import { Chargement } from "./components/ui";
import { AppCtx } from "./contexte";
import type { Moi } from "./types";
import Auth from "./pages/Auth";
import Maisons from "./pages/Maisons";
import EspaceMaison from "./pages/EspaceMaison";
import Invitation, { CLE_INVITATION } from "./pages/Invitation";
import Securite from "./pages/Securite";
import Double from "./pages/Double";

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
  // Une personne arrivée par un lien d'invitation y retourne dès qu'elle est connectée.
  const invitation = sessionStorage.getItem(CLE_INVITATION);
  const apres = invitation ? `/invitation/${invitation}` : "/";
  // En ligne, la double connexion est obligatoire : tant qu'elle n'est pas réglée, on ne voit que cet écran.
  if (moi && moi.double_obligatoire && !moi.double) {
    return <AppCtx.Provider value={{ moi, recharger }}><Routes><Route path="/securite" element={<Securite />} /><Route path="*" element={<Double />} /></Routes></AppCtx.Provider>;
  }
  return (
    <AppCtx.Provider value={{ moi, recharger }}>
      <Routes>
        <Route path="/double" element={moi ? <Double /> : <Navigate to="/connexion" />} />
        <Route path="/connexion" element={moi ? <Navigate to={apres} /> : <Auth mode="connexion" />} />
        <Route path="/inscription" element={moi ? <Navigate to={apres} /> : <Auth mode="inscription" />} />
        <Route path="/invitation/:jeton" element={<Invitation />} />
        <Route path="/securite" element={<Securite />} />
        <Route path="/" element={moi ? <Maisons /> : <Navigate to="/connexion" />} />
        <Route path="/m/:mid/*" element={moi ? <EspaceMaison /> : <Navigate to="/connexion" />} />
        <Route path="*" element={<Navigate to="/" />} />
      </Routes>
    </AppCtx.Provider>
  );
}

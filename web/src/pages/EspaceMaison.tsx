import { useCallback, useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes, useNavigate, useParams } from "react-router-dom";
import { Building2, CalendarDays, UserX, Clock3, Home, LineChart, LogOut, Settings2, Users } from "lucide-react";
import { api } from "../api";
import { Chargement } from "../components/ui";
import { Logo } from "../components/Logo";
import { MaisonCtx, useApp } from "../contexte";
import type { Maison } from "../types";
import Accueil from "./Accueil";
import Questionnaire from "./Questionnaire";
import Planning from "./Planning";
import Suivi from "./Suivi";
import Absences from "./Absences";
import EtapePostes from "./EtapePostes";
import EtapeEquipe from "./EtapeEquipe";
import { EtapeMaison } from "./EtapeMaison";
import EtapeRegles from "./EtapeRegles";
import Acces from "./Acces";

export default function EspaceMaison() {
  const { mid } = useParams();
  const { recharger: rechargerMoi } = useApp();
  const nav = useNavigate();
  const [maison, setMaison] = useState<Maison | null>(null);
  const [erreur, setErreur] = useState("");

  const recharger = useCallback(async () => {
    const m = await api.get<Maison>(`/maisons/${mid}`);
    setMaison(m);
    return m;
  }, [mid]);

  useEffect(() => { recharger().catch((e) => setErreur(e.message)); }, [recharger]);

  if (erreur) return <div className="vide">{erreur}</div>;
  if (!maison) return <Chargement />;
  const aujourdHui = new Date();
  const [pa, pm] = maison.premier_mois ? maison.premier_mois.split("-").map(Number) : [aujourdHui.getFullYear(), aujourdHui.getMonth() + 1];
  const courant = (aujourdHui.getFullYear() * 12 + aujourdHui.getMonth()) >= (pa * 12 + pm - 1)
    ? [aujourdHui.getFullYear(), aujourdHui.getMonth() + 1] : [pa, pm];
  const base = `/m/${maison.id}`;
  const regler = maison.peut_regler !== false;      // une personne invitée fait le planning, pas les réglages

  return (
    <MaisonCtx.Provider value={{ maison, setMaison, recharger }}>
      <div className="app">
        <aside className="sidebar">
          <div className="logo"><Logo taille={34} />BDM</div>
          <div className="maison-nom">{maison.nom}</div>
          <nav className="nav col gap-4">
            <NavLink to={base} end className={({ isActive }) => (isActive ? "actif" : "")}><Home size={17} />Accueil</NavLink>
            <NavLink to={`${base}/mois/${courant[0]}/${courant[1]}`} className={({ isActive }) => (isActive ? "actif" : "")}><CalendarDays size={17} />Planning du mois</NavLink>
            <NavLink to={`${base}/suivi/${courant[0]}`} className={({ isActive }) => (isActive ? "actif" : "")}><LineChart size={17} />Suivi sur 12 mois</NavLink>
            {regler && <NavLink to={`${base}/absences/${courant[0]}`} className={({ isActive }) => (isActive ? "actif" : "")}><UserX size={17} />Absences</NavLink>}
            {regler && <NavLink to={`${base}/equipe`} className={({ isActive }) => (isActive ? "actif" : "")}><Users size={17} />L'équipe</NavLink>}
            {regler && <NavLink to={`${base}/postes`} className={({ isActive }) => (isActive ? "actif" : "")}><Clock3 size={17} />Les postes</NavLink>}
            {regler && <NavLink to={`${base}/reglages`} className={({ isActive }) => (isActive ? "actif" : "")}><Settings2 size={17} />Règles et réglages</NavLink>}
          </nav>
          <div className="bas">
            <button onClick={() => nav("/")}><Building2 size={16} />Changer de maison</button>
            <button onClick={async () => { await api.post("/deconnexion"); await rechargerMoi(); nav("/connexion"); }}><LogOut size={16} />Se déconnecter</button>
          </div>
        </aside>
        <main className="main">
          <Routes>
            <Route index element={maison.questionnaire_etape < 5 ? (regler ? <Navigate to={`questionnaire/${maison.questionnaire_etape}`} /> : <PasPrete />) : <Accueil />} />
            <Route path="questionnaire/:etape" element={regler ? <Questionnaire /> : <Navigate to={base} />} />
            <Route path="mois/:an/:mo" element={<Planning />} />
            <Route path="suivi/:an" element={<Suivi />} />
            <Route path="absences/:an" element={regler ? <Absences /> : <Navigate to={base} />} />
            <Route path="equipe" element={!regler ? <Navigate to={base} /> : <PageSimple titre="L'équipe" sous="Qui fait quoi, statut, compteurs repris de tipee et particularités."><EtapeEquipe /></PageSimple>} />
            <Route path="postes" element={!regler ? <Navigate to={base} /> : <PageSimple titre="Les postes" sous="Vos symboles, horaires et besoins. Les heures comptées se calculent seules."><EtapePostes /></PageSimple>} />
            <Route path="reglages" element={!regler ? <Navigate to={base} /> : <PageSimple titre="Règles et réglages" sous="La maison et ses règles. Les règles de la CCT sont toujours appliquées."><div className="col gap-24"><EtapeMaison /><EtapeRegles /><Acces /></div></PageSimple>} />
            <Route path="*" element={<Navigate to={base} />} />
          </Routes>
        </main>
      </div>
    </MaisonCtx.Provider>
  );
}

function PasPrete() {
  return <div className="vide" style={{ padding: "64px 20px" }}><h2 style={{ color: "var(--ink)" }}>Cette maison n'est pas encore prête</h2><p className="mt-8">La personne qui la règle n'a pas fini. Revenez un peu plus tard.</p></div>;
}

function PageSimple({ titre, sous, children }: { titre: string; sous: string; children: React.ReactNode }) {
  return (
    <>
      <div className="page-head"><div><h1>{titre}</h1><div className="sub">{sous}</div></div></div>
      {children}
    </>
  );
}

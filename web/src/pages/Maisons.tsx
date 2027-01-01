import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Building2, ChevronRight, LogOut, Plus } from "lucide-react";
import { api } from "../api";
import { Bouton, Carte, Champ, useToast } from "../components/ui";
import { Logo } from "../components/Logo";
import { useApp } from "../contexte";
import type { Maison } from "../types";

export default function Maisons() {
  const { moi, recharger } = useApp();
  const nav = useNavigate();
  const toast = useToast();
  const [nom, setNom] = useState("");
  const [charge, setCharge] = useState(false);
  const maisons = moi?.maisons ?? [];

  async function creer(e: React.FormEvent) {
    e.preventDefault();
    setCharge(true);
    try {
      const m = await api.post<Maison>("/maisons", { nom });
      await recharger();
      nav(`/m/${m.id}/questionnaire/0`);
    } catch (x) {
      toast((x as Error).message, true);
    }
    setCharge(false);
  }

  return (
    <div style={{ maxWidth: 720, margin: "0 auto", padding: "56px 24px" }}>
      <div className="row" style={{ marginBottom: 28 }}>
        <Logo taille={34} />
        <h1 className="grow">BDM</h1>
        <span className="muted small">{moi?.email}</span>
        <Bouton variante="ghost" taille="sm" onClick={() => nav("/double")}>Double connexion{moi?.double ? " : activée" : ""}</Bouton>
        <Bouton variante="ghost" taille="sm" icone={<LogOut size={15} />} onClick={async () => { await api.post("/deconnexion"); await recharger(); nav("/connexion"); }}>Se déconnecter</Bouton>
      </div>
      {maisons.length > 0 && (
        <Carte titre="Vos maisons" pad={false} className="mt-16">
          {maisons.map((m) => (
            <button key={m.id} className="row btn-ghost" style={{ width: "100%", padding: "14px 18px", border: 0, borderBottom: "1px solid var(--line)", background: "none", cursor: "pointer", textAlign: "left" }}
              onClick={() => nav(m.questionnaire_etape >= 5 || m.peut_regler === false ? `/m/${m.id}` : `/m/${m.id}/questionnaire/${m.questionnaire_etape}`)}>
              <Building2 size={18} className="muted" />
              <span className="grow strong">{m.nom}</span>
              {m.questionnaire_etape < 5 && m.peut_regler !== false && <span className="badge badge-warn">Questionnaire à finir</span>}
              <ChevronRight size={16} className="muted" />
            </button>
          ))}
        </Carte>
      )}
      <Carte titre={maisons.length ? "Ajouter une maison" : "Commencer : votre maison"} className="mt-16">
        <form onSubmit={creer} className="col gap-12">
          <p className="muted">Un questionnaire de moins de 15 minutes, une page à la fois. L'appli garde tout ; on change ce qu'on veut plus tard.</p>
          <div className="row" style={{ alignItems: "flex-end" }}>
            <div className="grow"><Champ label="Nom de la maison"><input className="input" required value={nom} onChange={(e) => setNom(e.target.value)} placeholder="Maison des Tilleuls" /></Champ></div>
            <Bouton variante="primary" type="submit" chargement={charge} icone={<Plus size={16} />}>Commencer</Bouton>
          </div>
        </form>
      </Carte>
    </div>
  );
}

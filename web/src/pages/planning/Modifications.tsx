import { useRef, useState } from "react";
import { ArrowRight, CheckCircle2, Copy, Loader2 } from "lucide-react";
import { api, attendreTravail } from "../../api";
import { Alerte, Badge, Barre, Bouton, Champ, Modale, useToast } from "../../components/ui";
import type { EtatMois, ListeTipee, Proposition } from "../../types";
import { classes, copier, hm } from "../../util";

export type Genre = "absent" | "besoin" | "presence" | "echange" | "rdv";

export function ChoixJours({ e, valeur, onChange, un }: { e: EtatMois; valeur: number[]; onChange: (v: number[]) => void; un?: boolean }) {
  const decal = e.jours[0]?.js ?? 0;
  const [glisse, setGlisse] = useState<boolean | null>(null);
  const basculer = (j: number, mettre?: boolean) => {
    if (un) { onChange([j]); return; }
    const on = mettre ?? !valeur.includes(j);
    onChange(on ? [...new Set([...valeur, j])].sort((a, b) => a - b) : valeur.filter((x) => x !== j));
  };
  return (
    <div onMouseLeave={() => setGlisse(null)} onMouseUp={() => setGlisse(null)} style={{ userSelect: "none" }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 38px)", gap: 4 }}>
        {["Lu", "Ma", "Me", "Je", "Ve", "Sa", "Di"].map((j) => <div key={j} className="tiny muted strong" style={{ textAlign: "center" }}>{j}</div>)}
        {Array.from({ length: decal }, (_, i) => <div key={`v${i}`} />)}
        {e.jours.map((j) => {
          const on = valeur.includes(j.jour);
          return (
            <button key={j.jour} type="button" title={j.ferie ?? undefined}
              onMouseDown={() => { const v = !on; setGlisse(v); basculer(j.jour, v); }}
              onMouseEnter={() => glisse !== null && !un && basculer(j.jour, glisse)}
              style={{ height: 34, borderRadius: 7, border: "1px solid var(--line-2)", cursor: "pointer", fontWeight: 600,
                background: on ? "var(--primary)" : j.ferie ? "var(--ferie)" : j.weekend ? "var(--weekend)" : "#fff", color: on ? "#fff" : undefined }}>
              {j.jour}
            </button>
          );
        })}
      </div>
      {!un && <div className="tiny muted mt-4">Cliquez ou glissez pour choisir plusieurs jours.</div>}
    </div>
  );
}

const NOMS_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];

export default function Modification({ genre, e: e0, base: base0, onFermer: onFermer0, onEtat: onEtat0, onMois }: { genre: Genre; e: EtatMois; base: string; onFermer: () => void; onEtat: (x: EtatMois) => void; onMois?: (an: number, mo: number) => void }) {
  const toast = useToast();
  // On peut choisir un autre mois sans quitter la fenêtre. `autre` est alors l'état de ce mois-là.
  const [autre, setAutre] = useState<EtatMois | null>(null);
  const e = autre ?? e0;
  const touche = useRef<{ an: number; mo: number } | null>(null);
  const racine = base0.replace(/\/mois\/\d+\/\d+$/, "");
  const base = `${racine}/mois/${e.mois.annee}/${e.mois.mois}`;
  const onEtat = (x: EtatMois) => { if (autre) { setAutre(x); touche.current = { an: x.mois.annee, mo: x.mois.mois }; if (x.mois.annee === e0.mois.annee && x.mois.mois === e0.mois.mois) onEtat0(x); } else onEtat0(x); };
  // Si on a changé un autre mois, on montre ce mois-là en fermant.
  const onFermer = () => { onFermer0(); if (touche.current) onMois?.(touche.current.an, touche.current.mo); };
  const douzeMois = Array.from({ length: 12 }, (_, k) => { const n = e0.mois.annee * 12 + e0.mois.mois - 1 + k; return { an: Math.floor(n / 12), mo: (n % 12) + 1 }; });
  async function changerMois(an: number, mo: number) {
    setJours([]); setErreur(""); setProp(null);
    if (an === e0.mois.annee && mo === e0.mois.mois && !touche.current) { setAutre(null); return; }
    try { setAutre(await api.get<EtatMois>(`${racine}/mois/${an}/${mo}`)); } catch (x) { setErreur((x as Error).message); }
  }
  const [personne, setPersonne] = useState<number | "">("");
  const [personne2, setPersonne2] = useState<number | "">("");
  const [jours, setJours] = useState<number[]>([]);
  const [poste, setPoste] = useState<number | "">("");
  const [nombre, setNombre] = useState(0);
  const [qui, setQui] = useState<"personne" | "referent">("personne");
  const [accomp, setAccomp] = useState<number[]>([]);
  const [tous, setTous] = useState(false);
  const [heureRdv, setHeureRdv] = useState("");
  const [sorte, setSorte] = useState<"rdv" | "colloque" | "observation">("rdv");
  const [nomObs, setNomObs] = useState("");
  const [calcul, setCalcul] = useState<{ fraction: number } | null>(null);
  const [prop, setProp] = useState<{ travail: number; p: Proposition } | null>(null);
  const [tipee, setTipee] = useState<ListeTipee | null>(null);
  const [erreur, setErreur] = useState("");
  const [applique, setApplique] = useState(false);

  const titres: Record<Genre, string> = { absent: "Quelqu'un est absent", besoin: "Changer le nombre de personnes sur un poste", presence: "Quelqu'un doit être là", echange: "Échanger deux personnes", rdv: "Rendez-vous ou colloque pour un résident" };
  const sous: Record<Genre, string> = {
    absent: "Choisissez la personne et ses jours d'absence. L'appli propose 3 façons de la remplacer, en changeant le moins de cases possible. Aucun motif n'est demandé.",
    besoin: "Certains jours, il faut plus ou moins de monde sur un poste. Exemple : un résident rentre dans sa famille le week-end, il ne faut personne sur son accompagnement. Ou une sortie : il faut 2 personnes au lieu de 1.",
    presence: "Une personne doit travailler un jour précis. Exemple : elle accompagne un résident à un rendez-vous. L'appli s'arrange pour qu'elle soit là, et ajuste le reste. Aucun motif n'est demandé.",
    echange: "Deux personnes échangent leurs journées. L'appli dit tout de suite si la CCT le permet.",
    rdv: "Choisissez le résident, le mois et le jour. BDM vous dit qui est avec lui ce jour-là. Le planning ne bouge pas, et on n'écrit jamais le motif.",
  };

  async function chercher() {
    setErreur("");
    if (!jours.length) { setErreur("Choisissez au moins un jour."); return; }
    if (genre === "echange") {
      if (personne === "" || personne2 === "") { setErreur("Choisissez les deux personnes."); return; }
      try {
        const x = await api.post<EtatMois>(`${base}/echange`, { a: { personne, jour: jours[0] }, b: { personne: personne2, jour: jours[jours.length - 1] } });
        onEtat(x);
        setTipee(x.tipee ?? null);
        setApplique(true);
        const nouvelles = x.fautes.filter((f) => f.personne === personne || f.personne === personne2);
        if (nouvelles.length) setErreur(`Attention : ${nouvelles.map((f) => f.texte).join(" ")} Vous pouvez revenir en arrière avec « Plus », puis « Historique ».`);
      } catch (x) { setErreur((x as Error).message); }
      return;
    }
    const donnees: Record<string, unknown> = { jours };
    if (genre === "absent") { if (personne === "") { setErreur("Choisissez la personne."); return; } donnees.personne = personne; }
    if (genre === "besoin") { if (poste === "") { setErreur("Choisissez le poste."); return; } donnees.poste = poste; donnees.nombre = nombre; }
    if (genre === "presence") {
      if (qui === "personne") { if (personne === "") { setErreur("Choisissez la personne."); return; } donnees.personne = personne; if (poste !== "") donnees.postes = [poste]; }
      else { if (poste === "") { setErreur("Choisissez l'accompagnement."); return; } donnees.poste = poste; }
    }
    if (genre === "rdv" && sorte === "observation") {
      if (!nomObs.trim()) { setErreur("Écrivez le prénom de la personne qui vient."); return; }
      try {
        onEtat(await api.post<EtatMois>(`${base}/observation`, { jour: jours[0], nom: nomObs, heure: heureRdv }));
        toast("Journée d'observation ajoutée au planning.");
        onFermer();
      } catch (x) { setErreur((x as Error).message); }
      return;
    }
    if (genre === "rdv" && sorte !== "observation") {
      if (poste === "") { setErreur("Choisissez l'accompagnement du résident."); return; }
      try {
        onEtat(await api.post<EtatMois>(`${base}/colloque_resident`, { poste, jour: jours[0], heure: heureRdv, sorte }));
        toast(`${sorte === "rdv" ? "Rendez-vous" : "Colloque"} noté${autre ? ` en ${NOMS_MOIS[e.mois.mois - 1]}` : ""}. Le planning n'a pas bougé.`);
        onFermer();
      } catch (x) { setErreur((x as Error).message); }
      return;
    }
    if (genre === "rdv") {
      if (poste === "") { setErreur("Choisissez l'accompagnement."); return; }
      if (!accomp.length) { setErreur("Choisissez au moins une personne qui peut accompagner."); return; }
      Object.assign(donnees, { poste, personnes: accomp, tous: tous && accomp.length > 1, heure: heureRdv, sorte });
      if (!e.mois.a_un_plan) {
        try {
          onEtat(await api.post<EtatMois>(`${base}/rdv`, donnees));
          toast("Rendez-vous enregistré. Le planning en tiendra compte quand vous le générerez.");
          onFermer();
        } catch (x) { setErreur((x as Error).message); }
        return;
      }
    }
    setCalcul({ fraction: 0 });
    try {
      const { travail } = await api.post<{ travail: number }>(`${base}/proposer`, { genre, donnees });
      const p = await attendreTravail<Proposition>(travail, (f) => setCalcul({ fraction: f }));
      setProp({ travail, p });
    } catch (x) { setErreur((x as Error).message); }
    setCalcul(null);
  }

  async function valider(rang: number) {
    if (!prop) return;
    try {
      const x = await api.post<EtatMois>(`${base}/appliquer`, { travail: prop.travail, rang });
      onEtat(x);
      setTipee(x.tipee ?? null);
      setApplique(true);
      toast("Modification appliquée. Le reste du planning n'a pas bougé.");
    } catch (x) { toast((x as Error).message, true); }
  }

  const personnes = e.lignes;
  const accompagnements = e.postes.filter((p) => p.type === "accompagnement");
  const posteChoisi = e.postes.find((p) => p.id === poste);
  // Rendez-vous : pour chaque personne qui fait ce poste, ce qu'elle fait déjà ce jour-là.
  const jourRdv = jours[0];
  const candidats = genre === "rdv" && poste !== "" ? e.lignes.filter((l) => l.postes.includes(poste as number)) : [];
  const situation = (l: (typeof e.lignes)[number]) => {
    if (!jourRdv) return "";
    if (l.vacances.includes(jourRdv)) return "en vacances";
    if (l.absences.includes(jourRdv) || l.arrets.includes(jourRdv)) return "absent";
    const c = e.cases.find((x) => x.personne === l.id && x.jour === jourRdv);
    if (!c) return e.mois.a_un_plan ? "libre ce jour-là" : "";
    const sym = e.postes.find((p) => p.id === c.poste)?.symbole ?? "autre";
    return c.poste === poste ? `déjà sur ${sym}` : `travaille déjà (${sym})`;
  };
  // D'abord ceux qui travaillent ce jour-là, puis ceux qui sont libres (référent en premier), puis les absents.
  const rang = (l: (typeof e.lignes)[number]) => (situation(l).startsWith("déjà sur") ? 0 : 1) * 2 + (l.referent.includes(poste as number) ? 0 : 1);
  const tri = (x: typeof candidats) => [...x].sort((a, b) => rang(a) - rang(b));
  const travaille = (l: (typeof e.lignes)[number]) => !!jourRdv && e.cases.some((x) => x.personne === l.id && x.jour === jourRdv);
  const pasLa = (l: (typeof e.lignes)[number]) => ["en vacances", "absent"].includes(situation(l));
  const groupes = !jourRdv || !e.mois.a_un_plan
    ? [{ t: "", aide: "", l: tri(candidats) }]
    : [
        { t: "Ils travaillent ce jour-là", aide: "", l: tri(candidats.filter((l) => travaille(l) && !pasLa(l))) },
        { t: "Ils sont libres ce jour-là", aide: "Si vous en choisissez un, BDM change le planning pour qu'il travaille ce jour-là.", l: tri(candidats.filter((l) => !travaille(l) && !pasLa(l))) },
        { t: "Ils ne sont pas là", aide: "", l: candidats.filter(pasLa) },
      ];
  // Colloque pour un résident : les jours où le plus de personnes de son équipe travaillent déjà.
  const meilleurs = genre === "rdv" && sorte === "colloque" && poste !== "" && e.mois.a_un_plan
    ? e.jours.map((j) => ({ jour: j.jour, ids: candidats.filter((l) => e.cases.some((x) => x.personne === l.id && x.jour === j.jour)).map((l) => l.id) }))
        .filter((x) => x.ids.length > 0).sort((a, b) => b.ids.length - a.ids.length || a.jour - b.jour).slice(0, 5)
    : [];
  const avecLui = jourRdv ? e.lignes.filter((l) => e.cases.some((x) => x.personne === l.id && x.jour === jourRdv && x.poste === poste)) : [];
  const dejaBon = genre === "rdv" && !!jourRdv && accomp.some((i) => e.cases.some((x) => x.personne === i && x.jour === jourRdv && x.poste === poste)) && !(tous && accomp.length > 1);

  if (applique && tipee) {
    return (
      <Modale titre="À recopier dans tipee" sous="Seulement les cases qui changent, et un message prêt pour chaque personne. Rien n'est envoyé par l'appli." onFermer={onFermer} large
        pied={<Bouton variante="primary" onClick={onFermer}>Terminé</Bouton>}>
        {erreur && <div className="mt-8"><Alerte type="warn">{erreur}</Alerte></div>}
        <ListeTipeeVue liste={tipee} />
      </Modale>
    );
  }

  return (
    <Modale titre={titres[genre]} sous={sous[genre]} onFermer={onFermer} large={!!prop}
      pied={prop ? <Bouton onClick={() => setProp(null)}>Changer la demande</Bouton> : <><Bouton onClick={onFermer}>Annuler</Bouton><Bouton variante="primary" chargement={!!calcul} onClick={chercher}>{genre === "echange" ? "Échanger" : genre === "rdv" && sorte === "observation" ? "Ajouter au planning" : genre === "rdv" && sorte === "colloque" ? "Noter le colloque" : genre === "rdv" ? "Noter le rendez-vous" : "Chercher 3 solutions"}</Bouton></>}>
      {calcul ? (
        <div className="vide"><Loader2 className="spin" size={22} /><div className="mt-8">Le moteur cherche les meilleures réparations, en changeant le moins de cases possible…</div><div className="mt-12" style={{ maxWidth: 320, margin: "12px auto 0" }}><Barre fraction={calcul.fraction} /></div></div>
      ) : prop ? (
        <Solutions p={prop.p} onValider={valider} />
      ) : (
        <div className="grid-2" style={{ alignItems: "start" }}>
          <div className="col gap-16">
            {genre !== "echange" && genre !== "rdv" && e.fautes.length > 0 && (
              <Alerte type="warn">Ce planning a déjà {e.fautes.length} faute{e.fautes.length > 1 ? "s" : ""} (onglet « Contrôle »). Tant qu'elles sont là, l'appli ne peut pas proposer de solution propre. Corrigez-les, ou revenez en arrière avec « Plus », puis « Historique ».</Alerte>
            )}
            {genre === "presence" && (
              <Champ label="Qui doit être là ?" aide={qui === "referent" ? "Le référent d'un poste = une personne qui connaît bien ce résident. On les coche dans « L'équipe », colonne « Référent·e »." : undefined}>
                <div className="seg" style={{ alignSelf: "flex-start" }}>
                  <button type="button" className={qui === "personne" ? "on" : ""} onClick={() => setQui("personne")}>Une personne précise</button>
                  <button type="button" className={qui === "referent" ? "on" : ""} onClick={() => setQui("referent")}>Le référent d'un poste</button>
                </div>
              </Champ>
            )}
            {(genre === "absent" || genre === "echange" || (genre === "presence" && qui === "personne")) && (
              <Champ label={genre === "echange" ? "Première personne" : genre === "absent" ? "Qui est absent ?" : "Quelle personne ?"}>
                <select className="input" value={personne} onChange={(x) => setPersonne(x.target.value ? Number(x.target.value) : "")}>
                  <option value="">Choisir…</option>
                  {personnes.map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}
                </select>
              </Champ>
            )}
            {genre === "echange" && (
              <Champ label="Deuxième personne">
                <select className="input" value={personne2} onChange={(x) => setPersonne2(x.target.value ? Number(x.target.value) : "")}>
                  <option value="">Choisir…</option>
                  {personnes.filter((p) => p.id !== personne).map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}
                </select>
              </Champ>
            )}
            {genre === "besoin" && (
              <>
                <Champ label="Sur quel poste ?">
                  <select className="input" value={poste} onChange={(x) => { const v = x.target.value ? Number(x.target.value) : ""; setPoste(v); }}>
                    <option value="">Choisir…</option>
                    {e.postes.map((p) => <option key={p.id} value={p.id}>{p.symbole}</option>)}
                  </select>
                </Champ>
                <Champ label="Combien de personnes faut-il ces jours-là ?" aide={posteChoisi ? `D'habitude sur ce poste : ${Object.values(e.besoins[String(posteChoisi.id)] ?? {})[0] ?? 0}.` : "0 = il ne faut personne."}>
                  <div className="seg" style={{ alignSelf: "flex-start" }}>
                    {[0, 1, 2, 3].map((n) => <button key={n} type="button" className={nombre === n ? "on" : ""} onClick={() => setNombre(n)}>{n}</button>)}
                  </div>
                </Champ>
              </>
            )}
            {genre === "presence" && (
              <Champ label={qui === "referent" ? "Pour quel poste ?" : "Sur quel poste ? (facultatif)"} aide={qui === "referent" ? "Ce jour-là, ce poste sera tenu par un de ses référents." : undefined}>
                <select className="input" value={poste} onChange={(x) => setPoste(x.target.value ? Number(x.target.value) : "")}>
                  <option value="">{qui === "referent" ? "Choisir…" : "N'importe lequel"}</option>
                  {(qui === "referent" ? accompagnements : e.postes).map((p) => <option key={p.id} value={p.id}>{p.symbole}</option>)}
                </select>
              </Champ>
            )}
            {genre === "rdv" && (
              <>
                <Champ label="C'est quoi ?">
                  <div className="seg" style={{ alignSelf: "flex-start" }}>
                    <button type="button" className={sorte === "rdv" ? "on" : ""} onClick={() => setSorte("rdv")}>Un rendez-vous</button>
                    <button type="button" className={sorte === "colloque" ? "on" : ""} onClick={() => { setSorte("colloque"); if (!heureRdv) setHeureRdv("14:00"); }}>Un colloque pour un résident</button>
                    <button type="button" className={sorte === "observation" ? "on" : ""} onClick={() => setSorte("observation")}>Une journée d'observation</button>
                  </div>
                </Champ>
                {sorte === "observation" && (
                  <Champ label="Qui vient observer ?" aide="Une personne en plus ce jour-là. Elle se voit dans le planning, mais ne compte dans aucun calcul.">
                    <input className="input" value={nomObs} maxLength={40} placeholder="Prénom" onChange={(x) => setNomObs(x.target.value)} />
                  </Champ>
                )}
                {sorte !== "observation" && <Champ label="Pour quel accompagnement ?">
                  <select className="input" value={poste} onChange={(x) => { setPoste(x.target.value ? Number(x.target.value) : ""); setAccomp([]); }}>
                    <option value="">Choisir…</option>
                    {accompagnements.map((p) => <option key={p.id} value={p.id}>{p.symbole}</option>)}
                  </select>
                </Champ>}
                <Champ label="À quelle heure ? (facultatif)">
                  <input className="input" type="time" value={heureRdv} onChange={(x) => setHeureRdv(x.target.value)} style={{ maxWidth: 140 }} />
                </Champ>
                {poste !== "" && sorte === "colloque" && (
                  <Champ label="Qui sera là ?" aide="Le planning ne bouge pas. Viennent ceux de l'équipe du résident qui travaillent ce jour-là. Pendant le colloque, une personne libre reprend l'accompagnement.">
                    {!jourRdv ? <span className="muted small">Choisissez un jour à droite : BDM vous propose ceux où le plus de monde est là.</span> : (
                      <div className="col gap-8">
                        <div className="small"><span className="strong">Seront là ({candidats.filter((l) => travaille(l)).length} sur {candidats.length}) : </span>{candidats.filter((l) => travaille(l)).map((l) => l.prenom).join(", ") || "personne"}</div>
                        {candidats.some((l) => !travaille(l)) && <div className="small muted"><span className="strong">Ne travaillent pas ce jour-là : </span>{candidats.filter((l) => !travaille(l)).map((l) => `${l.prenom}${pasLa(l) ? ` (${situation(l)})` : ""}`).join(", ")}</div>}
                      </div>
                    )}
                  </Champ>
                )}
                {poste !== "" && sorte === "rdv" && (
                  <Champ label="Qui l'accompagne ?" aide="C'est la personne qui est avec le résident ce jour-là qui va au rendez-vous. Le planning ne bouge pas.">
                    {!jourRdv ? <span className="muted small">Choisissez le jour à droite.</span>
                      : !e.mois.a_un_plan ? <span className="small">Ce mois n'est pas encore fait. BDM garde le rendez-vous et vous dira qui accompagne dès que le planning existe.</span> : (
                        <div className="col gap-8">
                          {avecLui.length > 0
                            ? <Alerte type="ok">{avecLui.map((l) => l.prenom).join(" et ")} {avecLui.length > 1 ? "sont" : "est"} avec {posteChoisi?.symbole} ce jour-là : c'est {avecLui.length > 1 ? "eux" : avecLui[0].prenom} qui {avecLui.length > 1 ? "accompagnent" : "accompagne"}.</Alerte>
                            : <Alerte type="warn">Personne de l'équipe n'est sur {posteChoisi?.symbole} ce jour-là.</Alerte>}
                          <div className="small"><span className="strong">Font aussi cet accompagnement et travaillent ce jour-là : </span>{candidats.filter((l) => travaille(l) && !avecLui.includes(l)).map((l) => `${l.prenom} (${situation(l).replace("travaille déjà (", "").replace(")", "")})`).join(", ") || "personne d'autre"}</div>
                        </div>
                      )}
                  </Champ>
                )}
                {false && (
                  <Champ label="Qui peut accompagner ?" aide="Vous pouvez en choisir plusieurs. BDM vous dit ce que chacun fait déjà ce jour-là.">
                    <div className="col gap-4">
                      {!jourRdv && candidats.length > 0 && <span className="muted small">Choisissez d'abord le jour, à droite : BDM vous montre qui travaille ce jour-là.</span>}
                      {groupes.map((g) => g.l.length > 0 && (
                        <div key={g.t} className="col gap-4" style={{ marginBottom: 6 }}>
                          {jourRdv && <div className="small strong">{g.t}</div>}
                          {jourRdv && g.aide && <div className="tiny muted">{g.aide}</div>}
                          {g.l.map((l) => {
                            const on = accomp.includes(l.id);
                            const sit = situation(l);
                            const pris = sit === "en vacances" || sit === "absent";
                            const ref = l.referent.includes(poste as number);
                            return (
                              <label key={l.id} className="row" style={{ gap: 8, opacity: pris ? 0.5 : 1, cursor: pris ? "default" : "pointer" }}>
                                <input type="checkbox" checked={on} disabled={pris} onChange={() => setAccomp(on ? accomp.filter((i) => i !== l.id) : [...accomp, l.id])} />
                                <span className="strong">{l.nom}</span>
                                {ref && <span className="badge badge-ok">référent</span>}
                                {sit && <span className={sit.startsWith("déjà sur") ? "small" : "small muted"} style={sit.startsWith("déjà sur") ? { color: "var(--primary)", fontWeight: 600 } : undefined}>{sit}</span>}
                              </label>
                            );
                          })}
                        </div>
                      ))}
                      {candidats.length === 0 && <span className="muted small">Personne ne fait encore ce poste. Cochez-le dans « L'équipe ».</span>}
                    </div>
                  </Champ>
                )}
                {false && accomp.length > 1 && (
                  <Champ label="Il en faut combien ?">
                    <div className="seg" style={{ alignSelf: "flex-start" }}>
                      <button type="button" className={!tous ? "on" : ""} onClick={() => setTous(false)}>Une seule suffit</button>
                      <button type="button" className={tous ? "on" : ""} onClick={() => setTous(true)}>Toutes doivent être là</button>
                    </div>
                  </Champ>
                )}
                {false && dejaBon && <Alerte type="ok">C'est déjà bon : une des personnes choisies est sur ce poste ce jour-là. BDM garde le rendez-vous en mémoire.</Alerte>}
              </>
            )}
            {erreur && <Alerte type="danger">{erreur}</Alerte>}
          </div>
          <Champ label={genre === "presence" || genre === "rdv" ? "Quel jour ?" : genre === "echange" ? "Quel(s) jour(s) échanger ?" : "Quels jours ?"}>
            {(
              <select className="input" aria-label="Quel mois ?" style={{ marginBottom: 10, maxWidth: 220 }} value={`${e.mois.annee}-${e.mois.mois}`}
                onChange={(x) => { const [a, m] = x.target.value.split("-").map(Number); changerMois(a, m); }}>
                {douzeMois.map((x) => <option key={`${x.an}-${x.mo}`} value={`${x.an}-${x.mo}`}>{NOMS_MOIS[x.mo - 1]} {x.an}</option>)}
              </select>
            )}
            <ChoixJours e={e} valeur={jours} onChange={setJours} un={genre === "presence" || genre === "rdv"} />
            {genre === "rdv" && sorte === "colloque" && meilleurs.length > 0 && (
              <div className="col gap-4 mt-12">
                <div className="small strong">Les jours où le plus de monde est là</div>
                <div className="row-wrap" style={{ gap: 6 }}>
                  {meilleurs.map((x) => (
                    <button key={x.jour} type="button" className="chip" style={jours[0] === x.jour ? { background: "var(--primary)", color: "#fff", borderColor: "var(--primary)" } : undefined}
                      onClick={() => setJours([x.jour])}>
                      {e.jours[x.jour - 1]?.court} {x.jour} · {x.ids.length} sur {candidats.length}
                    </button>
                  ))}
                </div>
                <div className="tiny muted">Cliquez un jour pour le choisir.</div>
              </div>
            )}
          </Champ>
        </div>
      )}
    </Modale>
  );
}

function Solutions({ p, onValider }: { p: Proposition; onValider: (rang: number) => void }) {
  const aRemplacer = p.cases_retirees.filter((c) => c.remplace !== false);
  if (!p.solutions.length) return <Alerte type="warn">BDM n'a pas trouvé de solution qui respecte toutes les règles. Essayez avec moins de jours ou d'autres personnes, ou changez la case à la main dans la grille.</Alerte>;
  const seule = p.solutions.length === 1;
  return (
    <div className="col gap-12">
      <div className="row-wrap"><h3 className="grow">{p.titre}</h3></div>
      {!seule && <div className="muted">BDM a trouvé {p.solutions.length} façons de faire. Lisez la phrase de chacune et choisissez.</div>}
      {p.genre === "absent" && aRemplacer.length > 0 && (
        <div className="small muted">BDM prend d'abord un remplaçant. Il ne déplace un fixe que si aucun remplaçant ne peut.</div>
      )}
      {p.solutions.map((s) => {
        const rien = s.changements.length === 0;
        return (
          <div key={s.rang} className={classes("solution", s.rang === 1 && "conseillee")}>
            <div className="row">
              <h3>{seule ? "Ce que BDM propose" : `Solution ${s.rang}${s.rang === 1 ? " (conseillée)" : ""}`}</h3>
              <div className="grow" />
              <Bouton variante={s.rang === 1 ? "primary" : undefined} onClick={() => onValider(s.rang)}>{seule ? (rien ? "D'accord, enregistrer" : "Valider") : `Choisir la solution ${s.rang}`}</Bouton>
            </div>
            <div className="col gap-4" style={{ fontSize: 15 }}>
              {(s.phrases ?? []).map((x) => <div key={x} className="strong">{x}</div>)}
            </div>
            <div className="row-wrap">
              {s.fautes === 0 ? <Badge type="ok"><CheckCircle2 size={12} /> 0 faute CCT</Badge> : <Badge type="danger">{s.fautes} faute(s)</Badge>}
              {(s.interim_plus ?? 0) > 0 && <Badge type="warn">{s.interim_plus} journée{(s.interim_plus ?? 0) > 1 ? "s" : ""} d'intérim en plus</Badge>}
              {(s.interim_plus ?? 0) < 0 && <Badge type="ok">{-(s.interim_plus ?? 0)} journée{(s.interim_plus ?? 0) < -1 ? "s" : ""} d'intérim en moins</Badge>}
              {(s.interim_plus ?? 0) === 0 && <Badge type="ok">Pas d'intérim en plus</Badge>}
              <span className="muted small">{rien ? "Aucune case ne bouge dans le planning." : `${s.changements.length} case${s.changements.length > 1 ? "s" : ""} du planning ${s.changements.length > 1 ? "changent" : "change"} :`}</span>
            </div>
            {!rien && (
              <div>
                {s.changements.map((c, i) => (
                  <div key={i} className="chg">
                    <span className="num strong">{c.date}</span>
                    <span><strong>{c.nom}</strong> : <span className="muted">{c.avant ? `était sur ${c.avant}` : "était libre"}</span> <ArrowRight size={12} className="fleche" /> <strong>{c.apres ? `passe sur ${c.apres}` : "devient libre"}</strong></span>
                    <span />
                  </div>
                ))}
              </div>
            )}
            {!rien && s.effets.length > 0 && (
              <table className="table small" style={{ background: "var(--surface-2)", borderRadius: 8 }}>
                <tbody>
                  {s.effets.map((x) => (
                    <tr key={x.personne}>
                      <td className="strong">{x.nom}</td>
                      <td className="muted">{x.statut === "fixe" ? `fixe ${x.taux} %` : "remplaçant"}</td>
                      <td className="num">heures du mois : {hm(x.avant)} → <strong>{hm(x.apres)}</strong></td>
                      <td className="num muted">{x.statut === "fixe" ? `dû ${hm(x.du)}` : `voulu ${hm(x.volume ?? 0)}`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        );
      })}
    </div>
  );
}

export function ListeTipeeVue({ liste }: { liste: ListeTipee }) {
  const toast = useToast();
  const mail = liste.mail;
  const blocMail = mail && (
    <div>
      <h3>Le mail du besoin, tout prêt</h3>
      <div className="card col gap-8 mt-8" style={{ padding: "12px 14px" }}>
        <div className="small"><span className="muted">Pour : </span>{mail.destinataires.length ? mail.destinataires.join(", ") : <span className="muted">aucune adresse pour l'instant</span>}</div>
        {mail.manquent.length > 0 && <div className="tiny muted">Adresse à ajouter dans « Règles et réglages » : {mail.manquent.join(", ")}.</div>}
        <div className="small strong">{mail.sujet}</div>
        <div className="small" style={{ whiteSpace: "pre-wrap" }}>{mail.texte}</div>
        <div className="row" style={{ gap: 8 }}>
          <a className="btn btn-primary btn-sm" href={`mailto:${mail.destinataires.map(encodeURIComponent).join(",")}?subject=${encodeURIComponent(mail.sujet)}&body=${encodeURIComponent(mail.texte)}`}>Ouvrir dans ma messagerie</a>
          <Bouton taille="sm" variante="ghost" icone={<Copy size={14} />} onClick={() => { copier(`${mail.sujet}\n\n${mail.texte}`); toast("Mail copié."); }}>Copier</Bouton>
        </div>
        <div className="tiny muted">BDM n'envoie rien tout seul : vous relisez, puis vous envoyez.</div>
      </div>
    </div>
  );
  if (!liste.changements.length) return <div className="col gap-16">{blocMail}<Alerte type="info">Aucune case à changer dans tipee.</Alerte></div>;
  return (
    <div className="col gap-16">
      {blocMail}
      <table className="table">
        <thead><tr><th>Date</th><th>Personne</th><th>Avant</th><th>Après</th><th>Horaire</th></tr></thead>
        <tbody>
          {liste.changements.map((c, i) => (
            <tr key={i}><td className="num strong">{c.date}</td><td>{c.nom}</td><td className="muted">{c.avant ?? "libre"}</td><td className="strong">{c.apres ?? "libre"}</td><td className="num muted">{c.horaire ?? ""}</td></tr>
          ))}
        </tbody>
      </table>
      <div>
        <h3>Messages prêts à copier</h3>
        <div className="col gap-8 mt-8">
          {liste.messages.map((m) => (
            <div key={m.personne} className="card row" style={{ padding: "10px 12px" }}>
              <span className="grow small">{m.texte}</span>
              <Bouton taille="sm" variante="ghost" icone={<Copy size={14} />} onClick={() => { copier(m.texte); toast("Message copié."); }}>Copier</Bouton>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

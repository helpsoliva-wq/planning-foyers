import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  ArrowLeftRight, CalendarPlus, CheckCircle2, ChevronLeft, ChevronRight, ClipboardList, Copy, FileSpreadsheet, History,
  Mail, Palmtree, Pencil, Printer, RotateCcw, ShieldAlert, ShieldCheck, Sparkles, Table2, Timer, UserMinus, UserRoundCheck, Wand2,
} from "lucide-react";
import { api, arreterTravail, attendreTravail } from "../api";
import { Alerte, Badge, Barre, Bouton, Carte, Chargement, Modale, Panne, Segment, useToast } from "../components/ui";
import { useMaison } from "../contexte";
import type { EtatMois, ListeTipee } from "../types";
import { MOIS, copier, couleurTexte, heure, hm, moisSuivant } from "../util";
import Coller from "./Coller";
import Grille, { type Selection } from "./planning/Grille";
import Panneau from "./planning/Panneau";
import Modification, { ListeTipeeVue, type Genre } from "./planning/Modifications";
import SaisiesMois from "./planning/SaisiesMois";
import { ModaleVacances } from "./planning/Vacances";
import Heures from "./planning/Heures";

type Onglet = "grille" | "heures" | "saisies" | "controle" | "historique";

export default function Planning() {
  const { an, mo } = useParams();
  const annee = Number(an), mois = Number(mo);
  const { maison, setMaison } = useMaison();
  const nav = useNavigate();
  const toast = useToast();
  const [collage, setCollage] = useState(false);
  const [params, setParams] = useSearchParams();
  const [e, setE] = useState<EtatMois | null>(null);
  const [onglet, setOnglet] = useState<Onglet>("grille");
  const [sel, setSel] = useState<Selection>(null);
  const [gen, setGen] = useState<{ travail: number; fraction: number; prevu: number; ecoule: number; etape?: string } | null>(null);
  const [nbMois, setNbMois] = useState(1);
  const [panne, setPanne] = useState("");
  const arrete = useRef(false);
  const [modif, setModif] = useState<Genre | null>(null);
  const [vacances, setVacances] = useState(false);
  const [changes, setChanges] = useState(false);
  const [plus, setPlus] = useState(false);          // les boutons qu'on utilise rarement restent cachés
  const [vue, setVue] = useState<"tipee" | "mail" | null>(null);
  const [blocages, setBlocages] = useState<string[] | null>(null);
  const [tipee, setTipee] = useState<ListeTipee | null>(null);
  const [pinceau, setPinceau] = useState<number | "libre" | null>(null);
  const [semaineModele, setSemaineModele] = useState(1);
  const [aLaMain, setALaMain] = useState<boolean | null>(null);       // null : selon l'origine du planning
  const [confirmeCopie, setConfirmeCopie] = useState(false);
  const [copieEnCours, setCopieEnCours] = useState(false);
  const base = `/maisons/${maison.id}/mois/${annee}/${mois}`;

  const charger = useCallback(async () => {
    setE(await api.get<EtatMois>(base));
  }, [base]);
  const ouvrir = useCallback(() => {
    setE(null); setSel(null); setPanne("");
    charger().catch((x) => setPanne((x as Error).message));
  }, [charger]);

  useEffect(ouvrir, [ouvrir]);
  useEffect(() => {
    const a = params.get("action") as Genre | null;
    if (a && e?.mois.a_un_plan) { setModif(a); params.delete("action"); setParams(params, { replace: true }); }
    if (params.get("saisie") && e) {
      params.delete("saisie"); setParams(params, { replace: true });
      if (!e.mois.a_un_plan) api.post<EtatMois>(`${base}/vider`).then((x) => { setE(x); toast("Grille vide prête : cliquez sur une case pour la remplir."); });
    }
  }, [params, e, setParams, base, toast]);

  async function generer(nombre = 1) {
    setBlocages(null);
    const suite = nombre > 1;
    try {
      const { travail } = suite
        ? await api.post<{ travail: number }>(`${base}/generer_suite`, { nombre })
        : await api.post<{ travail: number }>(`${base}/generer`, { garder_verrous: true });
      arrete.current = false;
      setGen({ travail, fraction: 0, prevu: 0, ecoule: 0 });
      type Fin = { suite?: { mois: string; fautes: number; corrige: boolean; valide?: boolean; cases?: number } | null; statut: string; blocages?: string[]; duree?: number; faits?: string[]; gardes?: string[]; bloque?: string; en_cours?: string; rang?: number; nombre?: number };
      const r = await attendreTravail<Fin>(travail, (f, t) => setGen({
        travail, fraction: f, prevu: t.duree_prevue, ecoule: t.ecoule,
        etape: t.resultat?.en_cours ? `${t.resultat.en_cours} (mois ${t.resultat.rang} sur ${t.resultat.nombre})` : undefined,
      }));
      const faits = r.faits ?? [], gardes = r.gardes ?? [];
      const dejaFaits = gardes.length ? ` Déjà faits, pas touchés : ${gardes.join(", ")}.` : "";
      if (r.statut !== "OK") {
        const debut = suite && r.bloque ? [`Blocage sur ${r.bloque}.${faits.length ? ` Les mois faits avant sont gardés : ${faits.join(", ")}.` : ""}`] : [];
        setBlocages([...debut, ...(r.blocages?.length ? r.blocages : ["Aucun planning ne respecte toutes les règles obligatoires. Vérifiez les heures maximum, les postes de chacun et les absences."])]);
      } else if (suite) {
        toast(faits.length ? `${faits.length} mois faits : ${faits.join(", ")}. Chaque mois reste modifiable.${dejaFaits}` : `Rien à faire.${dejaFaits}`);
        setOnglet("grille");
      } else {
        const su = r.suite;
        toast(`Planning généré en ${Math.round(r.duree ?? 0)} secondes. Contrôle refait.${su ? (su.corrige ? ` ${su.mois} a été ajusté tout seul (${su.cases} case${(su.cases ?? 0) > 1 ? "s" : ""}) pour rester à 0 faute.` : ` Attention : ${su.mois} a maintenant ${su.fautes} faute${su.fautes > 1 ? "s" : ""} à la jonction. Ouvrez ${su.mois} et cliquez « Recalculer ».`) : ""}`, !!su && !su.corrige);
        setOnglet("grille");
      }
      await charger();
    } catch (x) {
      if (arrete.current) { toast(suite ? "Calcul arrêté. Les mois déjà finis sont gardés." : "Calcul arrêté. Rien n'a été changé."); await charger().catch(() => undefined); }
      else toast((x as Error).message, true);
    }
    setGen(null);
  }

  function arreterCalcul() {
    if (!gen || arrete.current) return;
    arrete.current = true;
    arreterTravail(gen.travail).catch(() => undefined);
  }

  async function valider() {
    try { setE(await api.post<EtatMois>(`${base}/valider`)); toast("Planning validé."); }
    catch (x) { toast((x as Error).message, true); }
  }

  const onEtat = (x: EtatMois) => { setE(x); if (x.tipee) setTipee(x.tipee); };

  async function choisir(s: Selection) {
    if (pinceau !== null && s?.type === "case") {
      try {
        setE(await api.post<EtatMois>(`${base}/case`, { personne: s.personne, jour: s.jour, poste: pinceau === "libre" ? null : pinceau }));
      } catch (x) { toast((x as Error).message, true); }
      return;
    }
    setSel(s);
  }

  async function copierSemaine() {
    if (copieEnCours) return;
    setCopieEnCours(true);
    try {
      setE(await api.post<EtatMois>(`${base}/copier-semaine`, { de: semaineModele }));
      toast("Semaine recopiée sur tout le mois. Pour revenir en arrière : onglet « Historique ».");
    } catch (x) { toast((x as Error).message, true); }
    setCopieEnCours(false);
    setConfirmeCopie(false);
  }
  if (panne) return <Panne message={panne} onReessayer={ouvrir} />;
  if (!e) return <Chargement />;
  // Un planning calculé par l'appli ne montre pas les outils de saisie à la main, sauf si on les demande.
  const saisieOuverte = aLaMain ?? (e.mois.infos.origine === "saisi");
  const [pa, pm] = moisSuivant(annee, mois, -1), [sa, sm] = moisSuivant(annee, mois, 1);
  const nbInterim = e.manques.reduce((s, m) => s + m.nombre, 0);
  const limite = new Date(e.mois.date_limite + "T12:00");
  const joursAvant = Math.ceil((limite.getTime() - Date.now()) / 86400000);

  return (
    <>
      <div className="page-head">
        <div>
          <div className="row">
            <button className="btn btn-ghost icon-btn" onClick={() => nav(`/m/${maison.id}/mois/${pa}/${pm}`)} aria-label="Mois d'avant"><ChevronLeft size={18} /></button>
            <h1 style={{ minWidth: 190, textAlign: "center" }}>
              <select className="mois-direct" aria-label="Aller directement à un mois" value={`${annee}-${mois}`}
                onChange={(x) => { const [a, m] = x.target.value.split("-"); nav(`/m/${maison.id}/mois/${a}/${m}`); }}>
                {[annee - 1, annee, annee + 1].map((a) => <optgroup key={a} label={String(a)}>{MOIS.map((n, k) => <option key={k} value={`${a}-${k + 1}`}>{n} {a}</option>)}</optgroup>)}
              </select>
            </h1>
            <button className="btn btn-ghost icon-btn" onClick={() => nav(`/m/${maison.id}/mois/${sa}/${sm}`)} aria-label="Mois suivant"><ChevronRight size={18} /></button>
          </div>
          <div className="row-wrap mt-8">
            {e.mois.a_un_plan && (e.fautes.length === 0 ? <Badge type="ok"><ShieldCheck size={12} /> 0 faute CCT</Badge> : <Badge type="danger"><ShieldAlert size={12} /> {e.fautes.length} faute{e.fautes.length > 1 ? "s" : ""}</Badge>)}
            {e.mois.a_un_plan && (nbInterim ? <Badge type="warn">Intérim : {nbInterim} case{nbInterim > 1 ? "s" : ""}</Badge> : <Badge type="ok">Pas d'intérim</Badge>)}
            {e.mois.etat === "valide" ? <Badge type="ok"><CheckCircle2 size={12} /> Validé</Badge> : e.mois.a_un_plan ? <Badge type="neutre">Brouillon</Badge> : null}
            {e.feries.length > 0 && <Badge type="neutre">Fériés : {e.feries.map((f) => `${f.jour} (${f.nom})`).join(", ")}</Badge>}
            {e.mois.infos.duree !== undefined && <span className="muted small row gap-4"><Timer size={13} />calculé en {Math.round(e.mois.infos.duree)} s</span>}
          </div>
        </div>
        <div className="right row-wrap">
          {!e.mois.a_un_plan && <Bouton icone={<Palmtree size={15} />} onClick={() => setVacances(true)}>Poser des vacances</Bouton>}
          {!e.mois.a_un_plan && <Bouton icone={<UserRoundCheck size={15} />} onClick={() => setModif("rdv")}>Rendez-vous</Bouton>}
          {!e.mois.a_un_plan && <Bouton variante="primary" icone={<Sparkles size={15} />} onClick={() => generer()} chargement={!!gen}>Générer le planning</Bouton>}
          {e.mois.a_un_plan && nbInterim > 0 && <Bouton icone={<Mail size={15} />} onClick={() => setVue("mail")}>Mail d'intérim</Bouton>}
          {e.mois.a_un_plan && <Bouton onClick={() => setPlus(!plus)}>{plus ? "Moins" : "Plus"}</Bouton>}
          {e.mois.a_un_plan && e.mois.etat !== "valide" && <Bouton variante="primary" icone={<CheckCircle2 size={15} />} disabled={e.fautes.length > 0} title={e.fautes.length ? "Un planning avec une faute ne peut pas être validé" : undefined} onClick={valider}>Valider</Bouton>}
        </div>
      </div>

      {e.mois.a_un_plan && (
        <div className="barre-outils">
          <Bouton icone={<UserMinus size={15} />} onClick={() => setModif("absent")}>Quelqu'un est absent</Bouton>
          <Bouton icone={<UserRoundCheck size={15} />} onClick={() => setModif("rdv")}>Rendez-vous</Bouton>
          <Bouton icone={<Palmtree size={15} />} onClick={() => setVacances(true)}>Poser des vacances</Bouton>
          <Bouton icone={<RotateCcw size={15} />} onClick={() => setChanges(true)}>Ce qui a changé</Bouton>
          <div className="grow" />
          <span className="muted small">{e.mois.etat !== "valide" && joursAvant >= 0 ? `À communiquer d'ici le ${limite.toLocaleDateString("fr-CH", { day: "numeric", month: "long" })} (dans ${joursAvant} jour${joursAvant > 1 ? "s" : ""})` : ""}</span>
        </div>
      )}

      {e.mois.a_un_plan && plus && (
        <div className="barre-outils">
          <Bouton icone={<CalendarPlus size={15} />} onClick={() => setModif("besoin")}>Changer le nombre de personnes sur un poste</Bouton>
          <Bouton icone={<ArrowLeftRight size={15} />} onClick={() => setModif("echange")}>Échanger deux personnes</Bouton>
          <Bouton icone={<Printer size={15} />} onClick={() => { setOnglet("grille"); setTimeout(() => window.print(), 50); }}>Imprimer A4</Bouton>
          <Bouton icone={<FileSpreadsheet size={15} />} onClick={() => setVue("tipee")}>Vue tipee</Bouton>
          <Bouton icone={<RotateCcw size={15} />} onClick={() => generer()} chargement={!!gen}>Recalculer</Bouton>
        </div>
      )}

      {blocages && (
        <div className="mt-8" style={{ marginBottom: 14 }}>
          <Alerte type="danger"><strong>Aucun planning possible avec toutes les règles obligatoires.</strong> Le moteur ne triche pas : voici ce qui débloquerait.
            <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>{blocages.map((b) => <li key={b}>{b}</li>)}</ul>
          </Alerte>
        </div>
      )}

      <div className="tabs">
        <button className={onglet === "grille" ? "on" : ""} onClick={() => setOnglet("grille")}><Table2 size={15} />Planning</button>
        <button className={onglet === "heures" ? "on" : ""} onClick={() => setOnglet("heures")}><Timer size={15} />Heures</button>
        {(plus || !e.mois.a_un_plan || onglet === "saisies") && <button className={onglet === "saisies" ? "on" : ""} onClick={() => setOnglet("saisies")}><ClipboardList size={15} />Vacances et compteurs</button>}
        <button className={onglet === "controle" ? "on" : ""} onClick={() => setOnglet("controle")}>{e.fautes.length ? <ShieldAlert size={15} className="danger" /> : <ShieldCheck size={15} />}Contrôle {e.fautes.length ? `(${e.fautes.length})` : ""}</button>
        {(plus || onglet === "historique") && <button className={onglet === "historique" ? "on" : ""} onClick={() => setOnglet("historique")}><History size={15} />Historique</button>}
      </div>

      {onglet === "grille" && e.mois.a_un_plan && !saisieOuverte && (
        <div className="row ne-pas-imprimer" style={{ marginBottom: 10 }}>
          <span className="muted small grow">Pour changer une case : cliquez dessus. Pour un absent ou un échange : les boutons du haut.</span>
          <Bouton taille="sm" variante="ghost" icone={<Pencil size={13} />} onClick={() => setALaMain(true)}>Remplir à la main</Bouton>
        </div>
      )}
      {onglet === "grille" && e.mois.a_un_plan && saisieOuverte && (
        <div className="card row-wrap ne-pas-imprimer" style={{ padding: "8px 12px", marginBottom: 12 }}>
          <span className="small strong">Remplir à la main</span>
          <span className="muted small">choisissez un symbole, puis cliquez sur les cases :</span>
          <div className="row gap-4">
            {e.postes.map((p) => (
              <button key={p.id} className="pastille" style={{ ...couleurTexte(p.couleur), border: pinceau === p.id ? `2px solid ${p.couleur}` : "2px solid transparent", cursor: "pointer" }}
                onClick={() => { setPinceau(pinceau === p.id ? null : p.id); setSel(null); }}>{p.symbole}</button>
            ))}
            <button className="pastille" style={{ background: "var(--weekend)", border: pinceau === "libre" ? "2px solid var(--ink-3)" : "2px solid transparent", cursor: "pointer" }}
              onClick={() => { setPinceau(pinceau === "libre" ? null : "libre"); setSel(null); }}>Libre</button>
          </div>
          {pinceau !== null && <Bouton taille="sm" variante="ghost" onClick={() => setPinceau(null)}>Arrêter</Bouton>}
          <div className="grow" />
          <span className="muted small">Recopier la semaine du</span>
          <select className="input input-sm" value={semaineModele} onChange={(x) => setSemaineModele(Number(x.target.value))}>
            {e.jours.filter((j) => j.js === 0 || j.jour === 1).map((j) => <option key={j.jour} value={j.jour}>{j.court} {j.jour}</option>)}
          </select>
          <Bouton taille="sm" icone={<Copy size={13} />} onClick={() => setConfirmeCopie(true)}>sur tout le mois…</Bouton>
          <Bouton taille="sm" variante="ghost" onClick={() => { setALaMain(false); setPinceau(null); }}>Fermer</Bouton>
        </div>
      )}
      {onglet === "grille" && e.observations.length > 0 && (
        <div className="row-wrap" style={{ gap: 6, marginBottom: 10 }}>
          <span className="small strong">Journées d'observation</span>
          {e.observations.map((o) => (
            <span key={`${o.jour}-${o.nom}`} className="chip" style={{ cursor: "default", height: "auto", padding: "4px 8px" }}>
              {e.jours[o.jour - 1]?.court ?? ""} {o.jour}{o.heure ? ` · ${o.heure.replace(":", " h ")}` : ""} · {o.nom}
              <button type="button" title="Enlever" onClick={async () => { try { setE(await api.del<EtatMois>(`${base}/observation?jour=${o.jour}&nom=${encodeURIComponent(o.nom)}`)); } catch (x) { toast((x as Error).message, true); } }}
                style={{ border: 0, background: "none", cursor: "pointer", color: "var(--ink-3)", padding: "0 0 0 4px" }}>×</button>
            </span>
          ))}
        </div>
      )}
      {onglet === "grille" && e.rendez_vous.length > 0 && (
        <div className="row-wrap" style={{ gap: 6, marginBottom: 10 }}>
          <span className="small strong">Rendez-vous et colloques du mois</span>
          {e.rendez_vous.map((r) => (
            <span key={`${r.jour}-${r.poste}`} className="chip" style={{ cursor: "default", height: "auto", padding: "4px 8px", borderColor: r.ok || !e.mois.a_un_plan ? undefined : "var(--danger, #dc2626)" }}
              title={r.leger && r.sorte === "rdv" ? "C'est la personne qui est avec le résident ce jour-là qui accompagne" : r.leger ? "Le planning ne bouge pas : viennent ceux de l'équipe qui travaillent ce jour-là" : r.tous ? "Toutes ces personnes doivent être là" : "Une de ces personnes doit tenir le poste"}>
              <span style={{ width: 9, height: 9, borderRadius: 3, background: r.couleur || "var(--primary)" }} />
              {r.sorte === "colloque" ? "Colloque · " : ""}{e.jours[r.jour - 1]?.court ?? ""} {r.jour}{r.heure ? ` · ${Number(r.heure.slice(0, 2))} h${r.heure.slice(3) === "00" ? "" : " " + r.heure.slice(3)}` : ""} · {r.symbole}{r.leger ? "" : ` · ${r.personnes.join(r.tous ? " et " : " ou ")}`}
              {e.mois.a_un_plan && r.leger && r.sorte === "rdv" && <span className="muted"> · {(r.tient ?? []).length ? `${r.tient!.join(" et ")} accompagne` : "personne sur ce poste ce jour-là"}</span>}
              {e.mois.a_un_plan && r.leger && r.sorte !== "rdv" && <span className="muted"> · {r.presents.length} sur {r.personnes.length} seront là{r.presents.length ? ` (${r.presents.join(", ")})` : ""}{(r.relais ?? []).length ? ` · reprend l'accompagnement : ${r.relais!.join(" ou ")}` : " · personne de libre pour reprendre l'accompagnement"}</span>}
              {e.mois.a_un_plan && !r.leger && <span className="muted">{r.ok ? ` · ${r.presents.join(", ")} y est` : " · personne pour l'instant"}</span>}
              <button type="button" title="Enlever ce rendez-vous" onClick={async () => { try { setE(await api.del<EtatMois>(`${base}/rdv?jour=${r.jour}&poste=${r.poste}`)); } catch (x) { toast((x as Error).message, true); } }}
                style={{ border: 0, background: "none", cursor: "pointer", color: "var(--ink-3)", padding: "0 0 0 4px" }}>×</button>
            </span>
          ))}
        </div>
      )}
      {onglet === "grille" && (
        e.mois.a_un_plan ? <Grille e={e} selection={sel} onChoisir={choisir} maisonNom={maison.nom} /> : (
          <Carte>
            <div className="vide" style={{ padding: "48px 20px" }}>
              <Wand2 size={30} />
              <h2 className="mt-12" style={{ color: "var(--ink)" }}>Le planning de {MOIS[mois - 1]} n'existe pas encore</h2>
              <p className="mt-8" style={{ maxWidth: 520, margin: "8px auto 0" }}>1. Entrez les vacances et les compteurs de tipee (onglet « Vacances et compteurs »). 2. Générez : le moteur construit le mois en respectant la CCT et vos règles.</p>
              <div className="row mt-16" style={{ justifyContent: "center" }}>
                <span className="small strong">Combien de mois d'un coup ?</span>
                <Segment valeur={nbMois} onChange={setNbMois} options={[1, 2, 3, 4, 6, 12].map((n) => ({ v: n, l: n === 12 ? "Toute l'année (12 mois)" : `${n} mois` }))} />
              </div>
              {nbMois > 1 && <p className="muted small mt-8">De {MOIS[mois - 1]} {annee} à {MOIS[moisSuivant(annee, mois, nbMois - 1)[1] - 1]} {moisSuivant(annee, mois, nbMois - 1)[0]}. Un mois déjà fait n'est pas touché. Chaque mois reste un brouillon jusqu'à ce que vous le validiez, et vous pourrez tout modifier.{nbMois >= 6 ? " Comptez environ une minute par mois." : ""}</p>}
              <div className="row mt-16" style={{ justifyContent: "center" }}>
                <Bouton onClick={() => setOnglet("saisies")}>Vacances et compteurs</Bouton>
                <Bouton variante="primary" icone={<Sparkles size={15} />} onClick={() => generer(nbMois)}>{nbMois === 12 ? "Générer toute l'année" : nbMois > 1 ? `Générer ${nbMois} mois` : "Générer le planning"}</Bouton>
                {maison.peut_regler !== false && <Bouton variante="ghost" onClick={() => setCollage(true)}>J'ai déjà mon planning : le coller</Bouton>}
                <Bouton variante="ghost" onClick={async () => setE(await api.post<EtatMois>(`${base}/vider`))}>ou le saisir à la main</Bouton>
              </div>
            </div>
          </Carte>
        )
      )}
      {onglet === "heures" && <Heures e={e} />}
      {onglet === "saisies" && <SaisiesMois e={e} base={base} onEtat={setE} />}
      {onglet === "controle" && <Controle e={e} onVoir={(f) => { if (f.personne && f.jour) { setOnglet("grille"); setSel({ type: "case", personne: f.personne, jour: f.jour }); } }} />}
      {onglet === "historique" && <Historique base={base} onEtat={onEtat} />}

      {sel && onglet === "grille" && <Panneau e={e} base={base} selection={sel} onFermer={() => setSel(null)} onEtat={setE} />}
      {vacances && <ModaleVacances maisonId={maison.id} personnes={e.lignes.map((l) => ({ id: l.id, nom: l.nom }))}
        accompagnements={e.postes.filter((p) => p.type === "accompagnement").map((p) => ({ id: p.id, symbole: p.symbole }))}
        du0={`${annee}-${String(mois).padStart(2, "0")}-01`} onFermer={() => setVacances(false)} onFait={charger} />}
      {modif && <Modification genre={modif} e={e} base={base} onFermer={() => setModif(null)} onEtat={setE} onMois={(a, m) => nav(`/m/${maison.id}/mois/${a}/${m}`)} />}
      {changes && <CeQuiAChange maisonId={maison.id} annee={annee} mois={mois} onFermer={() => setChanges(false)} />}
      {gen && (
        <Modale titre="Le moteur construit le planning" sous="Il cherche, parmi des milliards de plannings, celui qui respecte toutes les règles, priorité par priorité." onFermer={arreterCalcul}
          pied={<Bouton onClick={arreterCalcul}>Arrêter</Bouton>}>
          <div className="col gap-12" style={{ padding: "12px 0 8px" }}>
            <Barre fraction={gen.fraction} />
            <div className="row small muted">
              <span className="grow">{gen.etape ? `En ce moment : ${gen.etape}. ` : ""}{gen.prevu && gen.ecoule > gen.prevu + 10 ? "C'est un peu plus long que prévu. Encore quelques instants…" : "CCT, besoins, heures de chacun, week-ends, préférences…"}</span>
              <span className="strong" style={{ fontVariantNumeric: "tabular-nums" }}>{Math.floor(gen.ecoule / 60) > 0 ? `${Math.floor(gen.ecoule / 60)} min ` : ""}{Math.round(gen.ecoule % 60)} s</span>
            </div>
          </div>
        </Modale>
      )}
      {confirmeCopie && (
        <Modale titre="Recopier cette semaine sur tout le mois ?" onFermer={() => setConfirmeCopie(false)}
          pied={<><Bouton onClick={() => setConfirmeCopie(false)}>Annuler</Bouton><Bouton variante="danger" chargement={copieEnCours} onClick={copierSemaine}>Oui, remplacer tout le mois</Bouton></>}>
          <Alerte type="warn">Toutes les autres semaines du mois seront <strong>remplacées</strong> par la semaine du {semaineModele} {MOIS[mois - 1]}. C'est utile seulement pour remplir un planning vide.{e.mois.infos.origine === "genere" ? " Ce planning a été calculé par l'appli : le recopier va créer des fautes." : ""}</Alerte>
          <div className="muted small mt-8">Vous pourrez revenir en arrière dans l'onglet « Historique ».</div>
        </Modale>
      )}
      {collage && (
        <Modale titre={`Coller le planning de ${MOIS[mois - 1]} ${annee}`} onFermer={() => setCollage(false)} large>
          <Coller moisFixe={`${annee}-${String(mois).padStart(2, "0")}`} onFait={(r) => {
            setMaison(r.maison); setCollage(false); ouvrir();
            toast(`${r.cases} cases reprises. Le contrôle a été fait.`);
          }} />
        </Modale>
      )}
      {vue === "tipee" && <VueTipee e={e} onFermer={() => setVue(null)} />}
      {vue === "mail" && <MailInterim e={e} onFermer={() => setVue(null)} />}
      {tipee && !modif && (
        <Modale titre="À recopier dans tipee" sous="Seulement les cases qui changent." onFermer={() => setTipee(null)} large pied={<Bouton variante="primary" onClick={() => setTipee(null)}>Terminé</Bouton>}>
          <ListeTipeeVue liste={tipee} />
        </Modale>
      )}
    </>
  );
}

function Controle({ e, onVoir }: { e: EtatMois; onVoir: (f: EtatMois["fautes"][number]) => void }) {
  const autres = e.alertes;
  return (
    <div className="col gap-16">
      {e.fautes.length === 0 ? (
        <Alerte type="ok"><strong>0 faute CCT.</strong> Le contrôle indépendant (un programme écrit séparément du moteur) a repassé chaque règle obligatoire et chaque compteur, à la minute.</Alerte>
      ) : (
        <Carte titre={`${e.fautes.length} faute(s) à corriger avant de valider`} pad={false}>
          <table className="table"><tbody>
            {e.fautes.map((f, i) => (
              <tr key={i}>
                <td style={{ width: 230 }}><div className="strong small">{f.regle}</div><div className="tiny muted">{f.source}</div></td>
                <td>{f.texte}</td>
                <td className="r">{f.personne && f.jour ? <Bouton taille="sm" variante="ghost" onClick={() => onVoir(f)}>Voir</Bouton> : null}</td>
              </tr>
            ))}
          </tbody></table>
        </Carte>
      )}
      {autres.length > 0 && (
        <Carte titre="À regarder (pas des fautes)" pad={false}>
          <table className="table"><tbody>
            {autres.map((f, i) => <tr key={i}><td style={{ width: 230 }}><div className="strong small">{f.regle}</div><div className="tiny muted">{f.source}</div></td><td>{f.texte}</td></tr>)}
          </tbody></table>
        </Carte>
      )}
      <Carte titre="Mesures du mois">
        <div className="grid-4">
          <div><div className="muted small">Cases d'intérim</div><div className="strong num" style={{ fontSize: 20 }}>{e.mesures.interim ?? 0}</div></div>
          <div><div className="muted small">Sur un poste « jamais en intérim »</div><div className="strong num" style={{ fontSize: 20 }}>{e.mesures.interim_jamais ?? 0}</div></div>
          <div><div className="muted small">Jours de repos isolés</div><div className="strong num" style={{ fontSize: 20 }}>{e.mesures.repos_isoles ?? 0}</div></div>
          <div><div className="muted small">Heures hors de la zone visée (total)</div><div className="strong num" style={{ fontSize: 20 }}>{hm(e.mesures.hors_fenetre ?? 0)}</div></div>
        </div>
      </Carte>
    </div>
  );
}

type Changement = { id: number; quand: string; qui: string; libelle: string; annee: number; mois: number; nom_mois: string; premier: boolean; cases: number; detail: { jour: number; js: string; nom: string; avant: string | null; apres: string | null }[] };

/** « Ce qui a changé » : les derniers changements, sur ce mois ou sur tous les mois, avec le détail case par case. */
function CeQuiAChange({ maisonId, annee, mois, onFermer }: { maisonId: number; annee: number; mois: number; onFermer: () => void }) {
  const [liste, setListe] = useState<Changement[] | null>(null);
  const [ou, setOu] = useState<"mois" | "tout">("mois");
  const [ouvert, setOuvert] = useState<number | null>(null);
  useEffect(() => { api.get<Changement[]>(`/maisons/${maisonId}/changements`).then(setListe).catch(() => setListe([])); }, [maisonId]);
  const vus = (liste ?? []).filter((h) => ou === "tout" || (h.annee === annee && h.mois === mois));
  const nbMois = new Set((liste ?? []).map((h) => h.nom_mois)).size;
  return (
    <Modale titre="Ce qui a changé" sous="Chaque changement, du plus récent au plus ancien. Cliquez « Détail » pour voir les cases." onFermer={onFermer} large
      pied={<Bouton variante="primary" onClick={onFermer}>Fermer</Bouton>}>
      {!liste ? <Chargement /> : (
        <div className="col gap-12">
          <div className="seg" style={{ alignSelf: "flex-start" }}>
            <button type="button" className={ou === "mois" ? "on" : ""} onClick={() => setOu("mois")}>Ce mois</button>
            <button type="button" className={ou === "tout" ? "on" : ""} onClick={() => setOu("tout")}>Tous les mois{nbMois > 1 ? ` (${nbMois})` : ""}</button>
          </div>
          {vus.length === 0 && <div className="muted">Aucun changement pour l'instant.</div>}
          {vus.map((h) => (
            <div key={h.id} className="card" style={{ padding: "10px 12px" }}>
              <div className="row" style={{ gap: 10 }}>
                <div className="grow">
                  <div className="strong">{h.libelle}</div>
                  <div className="small muted">{h.nom_mois} · {new Date(h.quand).toLocaleString("fr-CH", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })} · {h.premier ? "premier planning du mois" : h.cases === 0 ? "aucune case changée" : `${h.cases} case${h.cases > 1 ? "s" : ""} changée${h.cases > 1 ? "s" : ""}`}</div>
                </div>
                {h.cases > 0 && !h.premier && <Bouton taille="sm" onClick={() => setOuvert(ouvert === h.id ? null : h.id)}>{ouvert === h.id ? "Fermer" : "Détail"}</Bouton>}
              </div>
              {ouvert === h.id && (
                <table className="table mt-8"><tbody>
                  {h.detail.map((c, i) => (
                    <tr key={i}><td className="num strong" style={{ width: 70 }}>{c.js} {c.jour}</td><td>{c.nom}</td><td className="muted">{c.avant ?? "libre"}</td><td style={{ width: 20 }}>→</td><td className="strong">{c.apres ?? "libre"}</td></tr>
                  ))}
                </tbody></table>
              )}
            </div>
          ))}
        </div>
      )}
    </Modale>
  );
}

function Historique({ base, onEtat }: { base: string; onEtat: (x: EtatMois) => void }) {
  const toast = useToast();
  const [liste, setListe] = useState<{ id: number; quand: string; qui: string; libelle: string; changements: number }[] | null>(null);
  const charger = useCallback(() => api.get<typeof liste>(`${base}/historique`).then(setListe), [base]);
  useEffect(() => { charger(); }, [charger]);
  if (!liste) return <Chargement />;
  return (
    <Carte titre="Qui a changé quoi, et quand" pad={false}>
      {liste.length === 0 ? <div className="vide">Aucun changement pour l'instant.</div> : (
        <table className="table"><tbody>
          {liste.map((h) => (
            <tr key={h.id}>
              <td className="num muted small" style={{ width: 150 }}>{new Date(h.quand).toLocaleString("fr-CH", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</td>
              <td>{h.libelle}</td>
              <td className="muted small">{h.qui}</td>
              <td className="r"><Bouton taille="sm" variante="ghost" icone={<RotateCcw size={13} />} onClick={async () => {
                try { onEtat(await api.post<EtatMois>(`${base}/historique/${h.id}/annuler`)); toast("Retour en arrière fait."); charger(); }
                catch (x) { toast((x as Error).message, true); }
              }}>Revenir avant</Bouton></td>
            </tr>
          ))}
        </tbody></table>
      )}
    </Carte>
  );
}

function VueTipee({ e, onFermer }: { e: EtatMois; onFermer: () => void }) {
  const postes = new Map(e.postes.map((p) => [p.id, p]));
  return (
    <Modale titre={`Vue tipee : ${e.mois.nom}`} sous="Rangé comme tipee : une personne après l'autre, jour par jour, avec les horaires." onFermer={onFermer} large
      pied={<Bouton variante="primary" onClick={onFermer}>Fermer</Bouton>}>
      <div className="col gap-16">
        {e.lignes.map((l) => {
          const cs = e.cases.filter((c) => c.personne === l.id).sort((a, b) => a.jour - b.jour);
          return (
            <div key={l.id}>
              <div className="row"><h3 className="grow">{l.nom}</h3><span className="muted small num">{cs.length} jours · {hm(l.prevu)}</span></div>
              <div className="row-wrap mt-4">
                {cs.map((c) => {
                  const p = c.poste != null ? postes.get(c.poste) : undefined;
                  const j = e.jours[c.jour - 1];
                  return (
                    <span key={c.jour} className="card small" style={{ padding: "3px 8px" }}>
                      <span className="muted">{j.court} {c.jour}</span> <span className="pastille" style={couleurTexte(p?.couleur ?? "#475569")}>{p?.symbole ?? "Autre"}</span>{" "}
                      <span className="num muted">{heure(c.debut ?? p?.debut ?? 0)}–{heure(c.fin ?? p?.fin ?? 0)}</span>
                    </span>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
    </Modale>
  );
}

function MailInterim({ e, onFermer }: { e: EtatMois; onFermer: () => void }) {
  const toast = useToast();
  return (
    <Modale titre="Mail d'intérim" sous="Une ligne par besoin. L'appli n'envoie rien : copiez le texte ou ouvrez votre messagerie." onFermer={onFermer}
      pied={<>
        <Bouton icone={<Copy size={15} />} onClick={() => { copier(e.mail_interim); toast("Texte copié."); }}>Copier</Bouton>
        <a className="btn btn-primary" href={`mailto:?subject=${encodeURIComponent(`Intérim ${e.mois.nom}`)}&body=${encodeURIComponent(e.mail_interim)}`}><Mail size={15} />Ouvrir la messagerie</a>
      </>}>
      <textarea className="input" readOnly rows={Math.min(20, e.mail_interim.split("\n").length + 1)} style={{ width: "100%", fontFamily: "inherit" }} value={e.mail_interim} />
    </Modale>
  );
}

export type Poste = {
  id?: number;
  symbole: string;
  description: string;
  debut: number;
  fin: number;
  pause: number;
  compte?: number;
  type: "accompagnement" | "court" | "nuit";
  besoin: number[];
  besoin_ferie: number | null;
  interim: "permis" | "jamais" | "vide_permis";
  couleur: string;
  remplace?: boolean | null;   // quand la personne est absente ; vide = selon le type (une journée courte : non)
};

export type Preferences = {
  max_affilee?: number | null;
  max_longs_affilee?: number | null;
  weekends_max?: number | null;
  marge?: [number, number] | null;
  bloc_repos?: { jours: number; repos: number } | null;
  bloc_libre?: { jours: number; fois: number } | null;
  jamais_meme_poste_de_suite?: boolean;
  part_max?: number;           // 100 = peut faire très souvent le même accompagnement
  memes_jours?: number[];
};

export type Personne = {
  id?: number;
  prenom: string;
  nom: string;
  statut: "fixe" | "remplacant";
  taux: number;
  volume_mois: number;
  postes: number[];
  referent: number[];
  solde: number;
  heures_annee: number;
  heures_annee_au: string;
  fin_contrat: string | null;
  jours_impossibles: number[];
  preferences: Preferences;
  remarques: string;
};

export type Reglages = {
  weekends_max_fixe: number;
  weekends_max_remplacant: number;
  weekends_entiers: boolean;
  max_affilee_fixe: number;
  max_affilee_remplacant: number;
  max_longs_affilee: number;
  interim_max_jour: number | null;
  fixes_max_weekend: number | null;
  meme_poste_weekend: boolean;
  variete: boolean;
  marge_basse: number;
  tolerance_haute: number;
  retour_solde: boolean;
  quota_annuel_remplacant: number;
  semaine_max_remplacant: number;
  semaine_mode_remplacant: "strict" | "moyenne2" | "alerte";
  depassement_volume_remplacant: number;
  mode_cout?: "equilibre" | "econome";
  destinataires_absence?: { interim: string; coordinateur: string; responsable: string };
  colloque: { actif: boolean; jour_semaine: number; postes: number[]; sans: number[]; sans_dates?: string[] };
  delai_communication_jours: number;
};

export type Maison = {
  id: number;
  nom: string;
  canton: string;
  semaine_minutes: number;
  valeur_jour: number;
  jour_employeur: string | null;
  premier_mois: string;
  espace_equipe: boolean;
  questionnaire_etape: number;
  peut_regler?: boolean;       // faux pour une personne invitée : elle fait le planning, pas les réglages
  reglages: Reglages;
  priorites: string[];
  feries: { date: string; nom: string }[];
  postes: (Poste & { id: number; compte: number })[];
  personnes: (Personne & { id: number })[];
};

export type Moi = {
  email: string;
  nom: string;
  maisons: { id: number; nom: string; questionnaire_etape: number; peut_regler?: boolean }[];
  double?: boolean;
  double_obligatoire?: boolean;
};

export type Faute = {
  code: string;
  regle: string;
  source: string;
  texte: string;
  personne: number | null;
  jour: number | null;
  impose?: boolean;
};

export type Case = {
  jour: number;
  personne: number;
  poste: number | null;
  compte: number;
  debut?: number;
  fin?: number;
};

export type Ligne = {
  id: number;
  nom: string;
  prenom: string;
  statut: "fixe" | "remplacant";
  taux: number;
  prevu: number;
  detail: string;
  du: number | null;
  cible: number;
  maximum: number;
  fenetre: [number, number];
  objectif_detail: string[];
  weekends: number;
  jours: number;
  semaines: Record<string, number>;
  vacances: number[];
  absences: number[];
  arrets: number[];
  requis: { jour: number; postes: number[] }[];
  remarques: string;
  postes: number[];
  referent: number[];
  ecart?: number;
  solde?: number;
  solde_fin?: number;
  volume?: number;
  quota_reste?: number | null;
  quota_annuel?: number;
  quota_apres?: number;
  rythme?: number | null;
};

export type PosteMois = { id: number; symbole: string; couleur: string; debut: number; fin: number; compte: number; type: string; interim: string; se_remplace?: boolean };

export type EtatMois = {
  mois: {
    id: number;
    annee: number;
    mois: number;
    nom: string;
    etat: "brouillon" | "valide";
    valide_le: string | null;
    a_faire_100: number;
    a_faire_calcule: number;
    a_faire_saisi: boolean;
    date_limite: string;
    a_un_plan: boolean;
    infos: { duree?: number; genere_le?: string; origine?: string };
  };
  jours: { jour: number; js: number; court: string; weekend: boolean; ferie: string | null }[];
  feries: { jour: number; nom: string }[];
  postes: PosteMois[];
  besoins: Record<string, Record<string, number>>;
  lignes: Ligne[];
  cases: Case[];
  verrous: { personne: number; jour: number }[];
  manques: { jour: number; poste: number; nombre: number; symbole: string }[];
  exceptions: { genre?: string; poste: number; jour: number; nombre?: number }[];
  observations: { jour: number; nom: string; heure: string }[];
  rendez_vous: { sorte: "rdv" | "colloque"; jour: number; heure: string; poste: number; symbole: string; couleur: string; personnes: string[]; personnes_ids: number[]; accompagnent: number[]; leger?: boolean; tient?: string[]; absents?: string[]; relais?: string[]; tous: boolean; presents: string[]; ok: boolean }[];
  fautes: Faute[];
  alertes: Faute[];
  mesures: Record<string, number>;
  mail_interim: string;
  tipee?: ListeTipee;
};

export type ListeTipee = {
  changements: { personne: number; nom: string; jour: number; date: string; avant: string | null; apres: string | null; horaire: string | null }[];
  messages: { personne: number; nom: string; texte: string }[];
  mail?: { destinataires: string[]; manquent: string[]; sujet: string; texte: string; besoins: { jour: number; date: string; symbole: string; nombre: number; horaire: string }[] };
};

export type Effet = {
  personne: number;
  nom: string;
  statut: string;
  taux: number;
  avant: number;
  apres: number;
  du: number | null;
  cible: number;
  semaine_max?: number;
  quota_apres?: number;
  volume?: number;
};

export type Solution = {
  phrases?: string[];
  interim_plus?: number;
  rang: number;
  changements: { personne: number; nom: string; jour: number; date: string; avant: string | null; apres: string | null }[];
  interim: number;
  manques: { jour: number; poste: number; nombre: number; symbole: string; date: string }[];
  fautes: number;
  effets: Effet[];
  optimal: boolean;
  duree: number;
};

export type Proposition = {
  titre: string;
  genre: string;
  solutions: Solution[];
  cases_retirees: { jour: number; poste: number | null; symbole: string; date: string; remplace?: boolean }[];
};

import i18n from "i18next";
import { initReactI18next } from "react-i18next";

const resources = {
  en: { translation: {
    nav: { overview:"Overview", saved:"Saved", likes:"Likes", comments:"Comments", settings:"Settings" },
    profile: {
      welcome: "Welcome to your profile. Explore your saved articles, likes, and comments, and adjust your preferences in {{settings}}.",
      settings: "Settings", displayName:"Display name", bio:"Bio",
      interests:"Interests (comma separated)", language:"Language", save:"Save",
      noBio:"No bio yet.", noneSaved:"No saved articles yet.", noneLikes:"No likes yet.",
      noneComments:"No comments yet.", openArticle:"Open article"
    },
    common: { back:"Back" }
  }},
  fr: { translation: {
    nav: { overview:"Aperçu", saved:"Enregistrés", likes:"Likes", comments:"Commentaires", settings:"Paramètres" },
    profile: {
      welcome:"Bienvenue sur votre profil. Consultez vos articles enregistrés, vos likes, vos commentaires, et modifiez vos préférences dans {{settings}}.",
      settings:"Paramètres", displayName:"Nom affiché", bio:"Bio",
      interests:"Centres d’intérêt (séparés par des virgules)", language:"Langue", save:"Enregistrer",
      noBio:"Pas encore de bio.", noneSaved:"Aucun article enregistré.", noneLikes:"Aucun like.",
      noneComments:"Aucun commentaire.", openArticle:"Ouvrir l’article"
    },
    common: { back:"Retour" }
  }},
  ar: { translation: {
    nav: { overview:"نظرة عامة", saved:"المحفوظات", likes:"الإعجابات", comments:"التعليقات", settings:"الإعدادات" },
    profile: {
      welcome:"مرحبًا بك في ملفك الشخصي. استكشف مقالاتك المحفوظة وإعجاباتك وتعليقاتك، وعدّل تفضيلاتك في {{settings}}.",
      settings:"الإعدادات", displayName:"الاسم المعروض", bio:"نبذة",
      interests:"الاهتمامات (مفصولة بفواصل)", language:"اللغة", save:"حفظ",
      noBio:"لا توجد نبذة بعد.", noneSaved:"لا توجد مقالات محفوظة.", noneLikes:"لا توجد إعجابات.",
      noneComments:"لا توجد تعليقات.", openArticle:"فتح المقال"
    },
    common: { back:"رجوع" }
  }},
};

i18n.use(initReactI18next).init({
  resources,
  lng: localStorage.getItem("lang") || "en",
  fallbackLng: "en",
  interpolation: { escapeValue: false },
});

export default i18n;

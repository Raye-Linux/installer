// Words of the welcome after the first sign-in: English, French, Spanish,
// German, Brazilian Portuguese and Italian. The
// pages read them through t(); new Welcome steps have English and French
// translations. Other languages fall back to English for these steps.
//
//   import "words.js" as W
//   Text { text: W.t(page.lang, "heading") }
//
// No key here is called "title", "text", "description", "detail",
// "errorText" or "placeholderText". tests/test_i18n.py sweeps every .qml
// and .js of this folder for those names followed by a literal, because
// that is a string going on the screen without passing through t(); a
// table key spelled like one of them would be read as exactly that
// defect. Same rule as the branding's strings.js.
.pragma library

var words = {
    en: {
        heading: "Write down your recovery key",
        why: "Your disk is encrypted. If you forget its password or move the disk to "
             + "another PC, this key is the only way to open it. Keep it somewhere other "
             + "than this PC.",
        copy: "Copy",
        copied: "Copied",
        save: "Save a copy…",
        savedBox: "I saved my recovery key",
        done: "Done",
        later: "Later",
        fileKind: "Text file (*.txt)"
    },
    fr: {
        heading: "Notez votre clé de récupération",
        why: "Votre disque est chiffré. Si vous oubliez son mot de passe ou si vous "
             + "déplacez le disque dans un autre PC, cette clé est le seul moyen de "
             + "l'ouvrir. Gardez-la ailleurs que sur ce PC.",
        copy: "Copier",
        copied: "Copiée",
        save: "Enregistrer une copie…",
        savedBox: "J'ai noté ma clé de récupération",
        done: "Terminé",
        later: "Plus tard",
        fileKind: "Fichier texte (*.txt)"
    },
    es: {
        heading: "Anota tu clave de recuperación",
        why: "Tu disco está cifrado. Si olvidas su contraseña o pasas el disco a otro "
             + "PC, esta clave es la única forma de abrirlo. Guárdala en otro lugar que "
             + "no sea este PC.",
        copy: "Copiar",
        copied: "Copiada",
        save: "Guardar una copia…",
        savedBox: "Guardé mi clave de recuperación",
        done: "Listo",
        later: "Más tarde",
        fileKind: "Archivo de texto (*.txt)"
    },
    de: {
        heading: "Notieren Sie Ihren Wiederherstellungsschlüssel",
        why: "Ihr Datenträger ist verschlüsselt. Wenn Sie sein Kennwort vergessen oder den "
             + "Datenträger in einen anderen PC einbauen, ist dieser Schlüssel die einzige "
             + "Möglichkeit, ihn zu öffnen. Bewahren Sie ihn nicht auf diesem PC auf.",
        copy: "Kopieren",
        copied: "Kopiert",
        save: "Kopie speichern…",
        savedBox: "Ich habe meinen Wiederherstellungsschlüssel gespeichert",
        done: "Fertig",
        later: "Später",
        fileKind: "Textdatei (*.txt)"
    },
    pt_BR: {
        heading: "Anote sua chave de recuperação",
        why: "Seu disco está criptografado. Se você esquecer a senha ou levar o disco para "
             + "outro PC, esta chave é a única forma de abri-lo. Guarde-a em outro lugar "
             + "que não seja este PC.",
        copy: "Copiar",
        copied: "Copiada",
        save: "Salvar uma cópia…",
        savedBox: "Salvei minha chave de recuperação",
        done: "Concluído",
        later: "Mais tarde",
        fileKind: "Arquivo de texto (*.txt)"
    },
    it: {
        heading: "Annota la chiave di ripristino",
        why: "Il disco è crittografato. Se dimentichi la password o sposti il disco su un "
             + "altro PC, questa chiave è l'unico modo per aprirlo. Conservala in un posto "
             + "diverso da questo PC.",
        copy: "Copia",
        copied: "Copiata",
        save: "Salva una copia…",
        savedBox: "Ho salvato la chiave di ripristino",
        done: "Fatto",
        later: "Più tardi",
        fileKind: "File di testo (*.txt)"
    }
};

var welcomeWords = {
    en: {
        welcomeHeading: "Welcome to Raye",
        welcomeBody: "Let’s finish setting up your PC. You can check for drivers and updates, install apps, set up a Raye account, and choose how your desktop looks.",
        driversHeading: "Drivers",
        driversBody: "Check for optional drivers for your hardware, such as your graphics card.",
        updatesHeading: "Updates",
        updatesBody: "Check for updates to keep your PC secure and up to date.",
        appsHeading: "Apps",
        appsBody: "Open the Store to find and install apps.",
        accountHeading: "Raye account",
        accountBody: "Open Settings to sign in or create a Raye account.",
        lookHeading: "Make Raye yours",
        lookBody: "Choose light or dark mode and a Windows 11 or Windows 10 look in Settings.",
        helpHeading: "Get help",
        helpBody: "Find guides in the handbook or ask the Raye community on Discord.",
        helpDiscord: "Join the Raye Discord",
        helpWebsite: "Visit the Raye website",
        helpHandbook: "Read the handbook",
        openSettings: "Open Settings",
        openStore: "Open the Store",
        welcomeBack: "Back",
        welcomeNext: "Next",
        welcomeSkip: "Skip",
        welcomeSkipAll: "Skip all",
        welcomeFinish: "Finish",
        welcomeSaveError: "Couldn’t save your progress. Please try again.",
        welcomeOpenError: "Couldn’t open that destination."
    },
    fr: {
        welcomeHeading: "Bienvenue dans Raye",
        welcomeBody: "Terminons la configuration de votre PC. Vous pouvez rechercher des pilotes et des mises à jour, installer des applications, configurer un compte Raye et choisir l’apparence de votre bureau.",
        driversHeading: "Pilotes",
        driversBody: "Recherchez des pilotes facultatifs pour votre matériel, par exemple pour votre carte graphique.",
        updatesHeading: "Mises à jour",
        updatesBody: "Recherchez les mises à jour pour protéger votre PC et le maintenir à jour.",
        appsHeading: "Applications",
        appsBody: "Ouvrez la boutique pour trouver et installer des applications.",
        accountHeading: "Compte Raye",
        accountBody: "Ouvrez les paramètres pour vous connecter ou créer un compte Raye.",
        lookHeading: "Personnalisez Raye",
        lookBody: "Choisissez le mode clair ou sombre et une apparence Windows 11 ou Windows 10 dans les paramètres.",
        helpHeading: "Obtenir de l’aide",
        helpBody: "Consultez les guides du manuel ou posez vos questions à la communauté Raye sur Discord.",
        helpDiscord: "Rejoindre le serveur Discord de Raye",
        helpWebsite: "Visiter le site de Raye",
        helpHandbook: "Lire le manuel",
        openSettings: "Ouvrir les paramètres",
        openStore: "Ouvrir la boutique",
        welcomeBack: "Retour",
        welcomeNext: "Suivant",
        welcomeSkip: "Passer",
        welcomeSkipAll: "Tout passer",
        welcomeFinish: "Terminer",
        welcomeSaveError: "Impossible d’enregistrer votre progression. Réessayez.",
        welcomeOpenError: "Impossible d’ouvrir cette destination."
    }
};

// The word for key in lang, falling back to English rather than showing
// the key name: a missing translation must read as a sentence, not as
// "heading". tst_firstrun.qml is what keeps the two tables level.
function t(lang, key) {
    var table = words[lang] || words.en;
    if (table[key] !== undefined)
        return table[key];
    var welcome = welcomeWords[lang] || welcomeWords.en;
    if (welcome[key] !== undefined)
        return welcome[key];
    return words.en[key] || welcomeWords.en[key] || "";
}

function keys(lang) {
    return Object.keys(words[lang] || {}).concat(Object.keys(welcomeWords[lang] || {})).sort();
}

function languages() {
    return Object.keys(words).sort();
}

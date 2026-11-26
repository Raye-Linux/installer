// Words of the welcome after the first sign-in: English, French, Spanish,
// German, Brazilian Portuguese and Italian. The
// pages read them through t(); tst_firstrun.qml checks both languages
// carry the same keys and that none is left untranslated.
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

// The word for key in lang, falling back to English rather than showing
// the key name: a missing translation must read as a sentence, not as
// "heading". tst_firstrun.qml is what keeps the two tables level.
function t(lang, key) {
    var table = words[lang] || words.en;
    if (table[key] !== undefined)
        return table[key];
    return words.en[key] !== undefined ? words.en[key] : "";
}

function keys(lang) {
    return Object.keys(words[lang] || {}).sort();
}

function languages() {
    return Object.keys(words).sort();
}

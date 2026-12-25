// Words of the welcome after the first sign-in: English and the eight
// languages of po/. The pages read them through t(); an unknown language or
// key falls back to English.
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
        copySaveError: "Couldn’t save a copy of the recovery key.",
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
        copySaveError: "Impossible d’enregistrer une copie de la clé de récupération.",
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
        copySaveError: "No se pudo guardar una copia de la clave de recuperación.",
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
        copySaveError: "Eine Kopie des Wiederherstellungsschlüssels konnte nicht gespeichert werden.",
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
        copySaveError: "Não foi possível salvar uma cópia da chave de recuperação.",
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
        copySaveError: "Non è stato possibile salvare una copia della chiave di ripristino.",
        fileKind: "File di testo (*.txt)"
    },
    uk: {
        heading: "Запишіть свій ключ відновлення",
        why: "Ваш диск зашифровано. Якщо ви забудете пароль або перенесете диск на інший ПК, цей ключ — єдиний спосіб відкрити його. Зберігайте його окремо від цього ПК.",
        copy: "Копіювати",
        copied: "Скопійовано",
        save: "Зберегти копію…",
        savedBox: "Я зберіг(ла) ключ відновлення",
        done: "Готово",
        later: "Пізніше",
        copySaveError: "Не вдалося зберегти копію ключа відновлення.",
        fileKind: "Текстовий файл (*.txt)"
    },
    ru: {
        heading: "Запишите ключ восстановления",
        why: "Ваш диск зашифрован. Если вы забудете его пароль или перенесёте диск на "
             + "другой ПК, этот ключ — единственный способ открыть его. Храните его "
             + "не на этом ПК.",
        copy: "Копировать",
        copied: "Скопировано",
        save: "Сохранить копию…",
        savedBox: "Я сохранил(а) ключ восстановления",
        done: "Готово",
        later: "Позже",
        fileKind: "Текстовый файл (*.txt)",
        copySaveError: "Не удалось сохранить копию ключа восстановления."
    },
    hu: {
        heading: "Írja fel a helyreállítási kulcsot",
        why: "A lemez titkosítva van. Ha elfelejti a jelszavát, vagy másik számítógépbe teszi a lemezt, csak ezzel a kulccsal nyitható meg. Ne ezen a számítógépen tárolja.",
        copy: "Másolás",
        copied: "Másolva",
        save: "Másolat mentése…",
        savedBox: "Elmentettem a helyreállítási kulcsot",
        done: "Kész",
        later: "Később",
        copySaveError: "Nem sikerült elmenteni a helyreállítási kulcs másolatát.",
        fileKind: "Szövegfájl (*.txt)"
    }
};

var welcomeWords = {
    en: {
        sheetHeading: "Set up this PC",
        sheetBody: "Everything here is also in Settings. You can close this page and do it later.",
        lookHeading: "Desktop style",
        driversLine: "For example for your graphics card",
        updatesLine: "Fixes that came out after your copy of Raye",
        appsLine: "Browsers, games, office and music",
        accountLine: "Optional, to use your settings on another PC",
        closeWelcome: "Close",
        welcomeHeading: "Welcome to Raye",
        driversHeading: "Drivers",
        updatesHeading: "Updates",
        appsHeading: "Apps",
        accountHeading: "Raye account",
        lookEleven: "Centered taskbar, round corners",
        lookTen: "Square tiles, Start on the left",
        lookSeven: "Glass windows, round Start button",
        helpDiscord: "Join the Raye Discord",
        helpHandbook: "Read the handbook",
        openSettings: "Open Settings",
        openStore: "Open the Store",
        welcomeSaveError: "Couldn’t save your progress. Please try again.",
        welcomeOpenError: "Couldn’t open that destination."
    },
    fr: {
        sheetHeading: "Configurer ce PC",
        sheetBody: "Tout ce qui est ici se trouve aussi dans les paramètres. Vous pouvez fermer cette page et le faire plus tard.",
        lookHeading: "Style du bureau",
        driversLine: "Par exemple pour votre carte graphique",
        updatesLine: "Les corrections parues après votre copie de Raye",
        appsLine: "Navigateurs, jeux, bureautique et musique",
        accountLine: "Facultatif, pour retrouver vos réglages sur un autre PC",
        closeWelcome: "Fermer",
        welcomeHeading: "Bienvenue dans Raye",
        driversHeading: "Pilotes",
        updatesHeading: "Mises à jour",
        appsHeading: "Applications",
        accountHeading: "Compte Raye",
        lookEleven: "Barre des tâches centrée, coins arrondis",
        lookTen: "Vignettes carrées, Démarrer à gauche",
        lookSeven: "Fenêtres à effet verre, bouton Démarrer rond",
        helpDiscord: "Rejoindre le serveur Discord de Raye",
        helpHandbook: "Lire le manuel",
        openSettings: "Ouvrir les paramètres",
        openStore: "Ouvrir la boutique",
        welcomeSaveError: "Impossible d’enregistrer votre progression. Réessayez.",
        welcomeOpenError: "Impossible d’ouvrir cette destination."
    },
    uk: {
        sheetHeading: "Налаштувати цей ПК",
        sheetBody: "Усе це є також у Параметрах. Ви можете закрити цю сторінку й зробити це пізніше.",
        lookHeading: "Стиль стільниці",
        driversLine: "Наприклад, для вашої відеокарти",
        updatesLine: "Виправлення, що вийшли після вашої копії Raye",
        appsLine: "Браузери, ігри, офіс і музика",
        accountLine: "Необов’язково, щоб мати свої налаштування на іншому ПК",
        closeWelcome: "Закрити",
        welcomeHeading: "Ласкаво просимо до Raye",
        driversHeading: "Драйвери",
        updatesHeading: "Оновлення",
        appsHeading: "Програми",
        accountHeading: "Обліковий запис Raye",
        lookEleven: "Панель завдань по центру, заокруглені кути",
        lookTen: "Квадратні плитки, «Пуск» ліворуч",
        lookSeven: "Вікна з ефектом скла, кругла кнопка «Пуск»",
        helpDiscord: "Приєднатися до Discord Raye",
        helpHandbook: "Читати довідник",
        openSettings: "Відкрити Параметри",
        openStore: "Відкрити Крамницю",
        welcomeSaveError: "Не вдалося зберегти поступ. Спробуйте ще раз.",
        welcomeOpenError: "Не вдалося відкрити це призначення."
    },
    ru: {
        sheetHeading: "Настройка этого ПК",
        sheetBody: "Всё это есть и в Параметрах. Вы можете закрыть эту страницу и сделать это позже.",
        lookHeading: "Стиль рабочего стола",
        driversLine: "Например, для вашей видеокарты",
        updatesLine: "Исправления, вышедшие после вашей копии Raye",
        appsLine: "Браузеры, игры, офис и музыка",
        accountLine: "Необязательно, чтобы иметь свои настройки на другом ПК",
        closeWelcome: "Закрыть",
        welcomeHeading: "Добро пожаловать в Raye",
        driversHeading: "Драйверы",
        updatesHeading: "Обновления",
        appsHeading: "Программы",
        accountHeading: "Учётная запись Raye",
        lookEleven: "Панель задач по центру, скруглённые углы",
        lookTen: "Квадратные плитки, «Пуск» слева",
        lookSeven: "Окна с эффектом стекла, круглая кнопка «Пуск»",
        helpDiscord: "Присоединиться к Discord Raye",
        helpHandbook: "Читать справочник",
        openSettings: "Открыть Параметры",
        openStore: "Открыть Магазин",
        welcomeSaveError: "Не удалось сохранить прогресс. Попробуйте ещё раз.",
        welcomeOpenError: "Не удалось открыть этот раздел."
    },
    es: {
        sheetHeading: "Configurar este PC",
        sheetBody: "Todo lo que hay aquí también está en Configuración. Puedes cerrar esta página y hacerlo más tarde.",
        lookHeading: "Estilo del escritorio",
        driversLine: "Por ejemplo, para tu tarjeta gráfica",
        updatesLine: "Correcciones publicadas después de tu copia de Raye",
        appsLine: "Navegadores, juegos, ofimática y música",
        accountLine: "Opcional, para usar tus ajustes en otro PC",
        closeWelcome: "Cerrar",
        welcomeHeading: "Te damos la bienvenida a Raye",
        driversHeading: "Controladores",
        updatesHeading: "Actualizaciones",
        appsHeading: "Aplicaciones",
        accountHeading: "Cuenta de Raye",
        lookEleven: "Barra de tareas centrada, esquinas redondeadas",
        lookTen: "Mosaicos cuadrados, Inicio a la izquierda",
        lookSeven: "Ventanas con efecto cristal, botón Inicio redondo",
        helpDiscord: "Unirse al Discord de Raye",
        helpHandbook: "Leer el manual",
        openSettings: "Abrir Configuración",
        openStore: "Abrir la Store",
        welcomeSaveError: "No se pudo guardar tu progreso. Vuelve a intentarlo.",
        welcomeOpenError: "No se pudo abrir ese destino."
    },
    de: {
        sheetHeading: "Diesen PC einrichten",
        sheetBody: "Alles hier finden Sie auch in den Einstellungen. Sie können diese Seite schließen und es später erledigen.",
        lookHeading: "Desktopstil",
        driversLine: "Zum Beispiel für Ihre Grafikkarte",
        updatesLine: "Korrekturen, die nach Ihrer Kopie von Raye erschienen sind",
        appsLine: "Browser, Spiele, Office und Musik",
        accountLine: "Optional, um Ihre Einstellungen auf einem anderen PC zu nutzen",
        closeWelcome: "Schließen",
        welcomeHeading: "Willkommen bei Raye",
        driversHeading: "Treiber",
        updatesHeading: "Updates",
        appsHeading: "Apps",
        accountHeading: "Raye-Konto",
        lookEleven: "Taskleiste in der Mitte, runde Ecken",
        lookTen: "Quadratische Kacheln, Start links",
        lookSeven: "Fenster in Glasoptik, runde Start-Schaltfläche",
        helpDiscord: "Dem Raye-Discord beitreten",
        helpHandbook: "Handbuch lesen",
        openSettings: "Einstellungen öffnen",
        openStore: "Store öffnen",
        welcomeSaveError: "Ihr Fortschritt konnte nicht gespeichert werden. Versuchen Sie es erneut.",
        welcomeOpenError: "Dieses Ziel konnte nicht geöffnet werden."
    },
    pt_BR: {
        sheetHeading: "Configurar este PC",
        sheetBody: "Tudo o que está aqui também está em Configurações. Você pode fechar esta página e fazer isso depois.",
        lookHeading: "Estilo da área de trabalho",
        driversLine: "Por exemplo, para a sua placa de vídeo",
        updatesLine: "Correções lançadas depois da sua cópia do Raye",
        appsLine: "Navegadores, jogos, escritório e música",
        accountLine: "Opcional, para usar suas configurações em outro PC",
        closeWelcome: "Fechar",
        welcomeHeading: "Boas-vindas ao Raye",
        driversHeading: "Drivers",
        updatesHeading: "Atualizações",
        appsHeading: "Aplicativos",
        accountHeading: "Conta Raye",
        lookEleven: "Barra de tarefas centralizada, cantos arredondados",
        lookTen: "Blocos quadrados, Iniciar à esquerda",
        lookSeven: "Janelas com efeito de vidro, botão Iniciar redondo",
        helpDiscord: "Entrar no Discord do Raye",
        helpHandbook: "Ler o manual",
        openSettings: "Abrir Configurações",
        openStore: "Abrir a Store",
        welcomeSaveError: "Não foi possível salvar seu progresso. Tente novamente.",
        welcomeOpenError: "Não foi possível abrir esse destino."
    },
    it: {
        sheetHeading: "Configura questo PC",
        sheetBody: "Tutto ciò che trovi qui è anche in Impostazioni. Puoi chiudere questa pagina e farlo più tardi.",
        lookHeading: "Stile del desktop",
        driversLine: "Per esempio per la scheda grafica",
        updatesLine: "Correzioni uscite dopo la tua copia di Raye",
        appsLine: "Browser, giochi, ufficio e musica",
        accountLine: "Facoltativo, per usare le tue impostazioni su un altro PC",
        closeWelcome: "Chiudi",
        welcomeHeading: "Benvenuto in Raye",
        driversHeading: "Driver",
        updatesHeading: "Aggiornamenti",
        appsHeading: "App",
        accountHeading: "Account Raye",
        lookEleven: "Barra delle applicazioni al centro, angoli arrotondati",
        lookTen: "Riquadri quadrati, Start a sinistra",
        lookSeven: "Finestre effetto vetro, pulsante Start rotondo",
        helpDiscord: "Entra nel Discord di Raye",
        helpHandbook: "Leggi il manuale",
        openSettings: "Apri Impostazioni",
        openStore: "Apri lo Store",
        welcomeSaveError: "Impossibile salvare i progressi. Riprova.",
        welcomeOpenError: "Impossibile aprire questa destinazione."
    },
    hu: {
        sheetHeading: "A PC beállítása",
        sheetBody: "Mindez a Beállításokban is megtalálható. Bezárhatja ezt az oldalt, és később is elvégezheti.",
        lookHeading: "Asztal stílusa",
        driversLine: "Például a videokártyához",
        updatesLine: "A Raye Ön által telepített példánya után megjelent javítások",
        appsLine: "Böngészők, játékok, iroda és zene",
        accountLine: "Nem kötelező; a beállításait egy másik PC-n is használhatja",
        closeWelcome: "Bezárás",
        welcomeHeading: "Üdvözli a Raye",
        driversHeading: "Illesztőprogramok",
        updatesHeading: "Frissítések",
        appsHeading: "Alkalmazások",
        accountHeading: "Raye-fiók",
        lookEleven: "Középre igazított tálca, lekerekített sarkok",
        lookTen: "Szögletes csempék, Start gomb a bal oldalon",
        lookSeven: "Üveghatású ablakok, kerek Start gomb",
        helpDiscord: "Csatlakozás a Raye Discordhoz",
        helpHandbook: "A kézikönyv elolvasása",
        openSettings: "Beállítások megnyitása",
        openStore: "Áruház megnyitása",
        welcomeSaveError: "Nem sikerült menteni a haladást. Próbálja újra.",
        welcomeOpenError: "Nem sikerült megnyitni a célhelyet."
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

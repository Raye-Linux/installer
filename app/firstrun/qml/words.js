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
        lookBody: "Pick the layout of your desktop. You can change it, and light or dark mode, in Settings at any time.",
        lookEleven: "Windows 11 style",
        lookElevenLine: "Centered taskbar, rounded corners, Settings with a side list",
        lookTen: "Windows 10 style",
        lookTenLine: "Taskbar on the left, square corners, Start with tiles, tabs in Task Manager",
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
        lookBody: "Choisissez la disposition de votre bureau. Vous pourrez la changer, ainsi que le mode clair ou sombre, à tout moment dans les paramètres.",
        lookEleven: "Style Windows 11",
        lookElevenLine: "Barre des tâches centrée, coins arrondis, paramètres avec une liste latérale",
        lookTen: "Style Windows 10",
        lookTenLine: "Barre des tâches à gauche, coins carrés, menu Démarrer avec des vignettes, onglets dans le Gestionnaire des tâches",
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
    },
    uk: {
        welcomeHeading: "Ласкаво просимо до Raye",
        welcomeBody: "Завершімо налаштування вашого ПК. Ви можете перевірити драйвери й оновлення, встановити програми, налаштувати обліковий запис Raye та обрати вигляд стільниці.",
        driversHeading: "Драйвери",
        driversBody: "Перевірте наявність додаткових драйверів для вашого обладнання, наприклад для відеокарти.",
        updatesHeading: "Оновлення",
        updatesBody: "Перевірте наявність оновлень, щоб ваш ПК залишався захищеним і актуальним.",
        appsHeading: "Програми",
        appsBody: "Відкрийте Крамницю, щоб знайти та встановити програми.",
        accountHeading: "Обліковий запис Raye",
        accountBody: "Відкрийте Параметри, щоб увійти або створити обліковий запис Raye.",
        lookHeading: "Зробіть Raye своїм",
        lookBody: "Оберіть вигляд робочого столу. Його, як і світлу чи темну тему, можна будь-коли змінити в Параметрах.",
        lookEleven: "Стиль Windows 11",
        lookElevenLine: "Панель завдань по центру, заокруглені кути, Параметри з бічним списком",
        lookTen: "Стиль Windows 10",
        lookTenLine: "Панель завдань ліворуч, прямі кути, меню «Пуск» із плитками, вкладки в Диспетчері завдань",
        helpHeading: "Допомога",
        helpBody: "Знаходьте посібники в довіднику або запитуйте спільноту Raye у Discord.",
        helpDiscord: "Приєднатися до Discord Raye",
        helpWebsite: "Відвідати сайт Raye",
        helpHandbook: "Читати довідник",
        openSettings: "Відкрити Параметри",
        openStore: "Відкрити Крамницю",
        welcomeBack: "Назад",
        welcomeNext: "Далі",
        welcomeSkip: "Пропустити",
        welcomeSkipAll: "Пропустити все",
        welcomeFinish: "Завершити",
        welcomeSaveError: "Не вдалося зберегти поступ. Спробуйте ще раз.",
        welcomeOpenError: "Не вдалося відкрити це призначення."
    },
    ru: {
        welcomeHeading: "Добро пожаловать в Raye",
        welcomeBody: "Завершим настройку вашего ПК. Вы можете проверить драйверы и обновления, установить программы, настроить учётную запись Raye и выбрать оформление рабочего стола.",
        driversHeading: "Драйверы",
        driversBody: "Проверьте наличие дополнительных драйверов для вашего оборудования, например для видеокарты.",
        updatesHeading: "Обновления",
        updatesBody: "Проверьте наличие обновлений, чтобы ваш ПК оставался защищённым и актуальным.",
        appsHeading: "Программы",
        appsBody: "Откройте Магазин, чтобы находить и устанавливать программы.",
        accountHeading: "Учётная запись Raye",
        accountBody: "Откройте Параметры, чтобы войти или создать учётную запись Raye.",
        lookHeading: "Сделайте Raye своим",
        lookBody: "Выберите вид рабочего стола. Его, как и светлую или тёмную тему, можно в любой момент изменить в Параметрах.",
        lookEleven: "Стиль Windows 11",
        lookElevenLine: "Панель задач по центру, скруглённые углы, Параметры с боковым списком",
        lookTen: "Стиль Windows 10",
        lookTenLine: "Панель задач слева, прямые углы, меню «Пуск» с плитками, вкладки в Диспетчере задач",
        helpHeading: "Помощь",
        helpBody: "Ищите руководства в справочнике или задавайте вопросы сообществу Raye в Discord.",
        helpDiscord: "Присоединиться к Discord Raye",
        helpWebsite: "Посетить сайт Raye",
        helpHandbook: "Читать справочник",
        openSettings: "Открыть Параметры",
        openStore: "Открыть Магазин",
        welcomeBack: "Назад",
        welcomeNext: "Далее",
        welcomeSkip: "Пропустить",
        welcomeSkipAll: "Пропустить все",
        welcomeFinish: "Завершить",
        welcomeSaveError: "Не удалось сохранить прогресс. Попробуйте ещё раз.",
        welcomeOpenError: "Не удалось открыть этот раздел."
    },
    es: {
        welcomeHeading: "Te damos la bienvenida a Raye",
        welcomeBody: "Vamos a terminar de configurar tu PC. Puedes buscar controladores y actualizaciones, instalar aplicaciones, configurar una cuenta de Raye y elegir el aspecto de tu escritorio.",
        driversHeading: "Controladores",
        driversBody: "Busca controladores opcionales para tu hardware, como la tarjeta gráfica.",
        updatesHeading: "Actualizaciones",
        updatesBody: "Busca actualizaciones para mantener tu PC seguro y al día.",
        appsHeading: "Aplicaciones",
        appsBody: "Abre la Store para buscar e instalar aplicaciones.",
        accountHeading: "Cuenta de Raye",
        accountBody: "Abre Configuración para iniciar sesión o crear una cuenta de Raye.",
        lookHeading: "Haz tuyo Raye",
        lookBody: "Elige la disposición de tu escritorio. Puedes cambiarla, igual que el modo claro u oscuro, en Configuración en cualquier momento.",
        lookEleven: "Estilo Windows 11",
        lookElevenLine: "Barra de tareas centrada, esquinas redondeadas, Configuración con una lista lateral",
        lookTen: "Estilo Windows 10",
        lookTenLine: "Barra de tareas a la izquierda, esquinas rectas, Inicio con mosaicos, pestañas en el Administrador de tareas",
        helpHeading: "Obtener ayuda",
        helpBody: "Encuentra guías en el manual o pregunta a la comunidad de Raye en Discord.",
        helpDiscord: "Unirse al Discord de Raye",
        helpWebsite: "Visitar el sitio web de Raye",
        helpHandbook: "Leer el manual",
        openSettings: "Abrir Configuración",
        openStore: "Abrir la Store",
        welcomeBack: "Atrás",
        welcomeNext: "Siguiente",
        welcomeSkip: "Omitir",
        welcomeSkipAll: "Omitir todo",
        welcomeFinish: "Finalizar",
        welcomeSaveError: "No se pudo guardar tu progreso. Vuelve a intentarlo.",
        welcomeOpenError: "No se pudo abrir ese destino."
    },
    de: {
        welcomeHeading: "Willkommen bei Raye",
        welcomeBody: "Richten wir Ihren PC fertig ein. Sie können nach Treibern und Updates suchen, Apps installieren, ein Raye-Konto einrichten und das Aussehen Ihres Desktops wählen.",
        driversHeading: "Treiber",
        driversBody: "Nach optionalen Treibern für Ihre Hardware suchen, etwa für die Grafikkarte.",
        updatesHeading: "Updates",
        updatesBody: "Nach Updates suchen, damit Ihr PC sicher und aktuell bleibt.",
        appsHeading: "Apps",
        appsBody: "Öffnen Sie den Store, um Apps zu finden und zu installieren.",
        accountHeading: "Raye-Konto",
        accountBody: "Öffnen Sie die Einstellungen, um sich anzumelden oder ein Raye-Konto zu erstellen.",
        lookHeading: "Machen Sie Raye zu Ihrem",
        lookBody: "Wählen Sie das Layout Ihres Desktops. Sie können es sowie den hellen oder dunklen Modus jederzeit in den Einstellungen ändern.",
        lookEleven: "Windows-11-Stil",
        lookElevenLine: "Zentrierte Taskleiste, abgerundete Ecken, Einstellungen mit Seitenliste",
        lookTen: "Windows-10-Stil",
        lookTenLine: "Taskleiste links, eckige Ecken, Start mit Kacheln, Registerkarten im Task-Manager",
        helpHeading: "Hilfe erhalten",
        helpBody: "Anleitungen finden Sie im Handbuch, oder fragen Sie die Raye-Community auf Discord.",
        helpDiscord: "Dem Raye-Discord beitreten",
        helpWebsite: "Raye-Website besuchen",
        helpHandbook: "Handbuch lesen",
        openSettings: "Einstellungen öffnen",
        openStore: "Store öffnen",
        welcomeBack: "Zurück",
        welcomeNext: "Weiter",
        welcomeSkip: "Überspringen",
        welcomeSkipAll: "Alle überspringen",
        welcomeFinish: "Fertig stellen",
        welcomeSaveError: "Ihr Fortschritt konnte nicht gespeichert werden. Versuchen Sie es erneut.",
        welcomeOpenError: "Dieses Ziel konnte nicht geöffnet werden."
    },
    pt_BR: {
        welcomeHeading: "Boas-vindas ao Raye",
        welcomeBody: "Vamos terminar de configurar seu PC. Você pode procurar drivers e atualizações, instalar aplicativos, configurar uma conta Raye e escolher a aparência da área de trabalho.",
        driversHeading: "Drivers",
        driversBody: "Procure drivers opcionais para o seu hardware, como a placa de vídeo.",
        updatesHeading: "Atualizações",
        updatesBody: "Verifique se há atualizações para manter seu PC seguro e em dia.",
        appsHeading: "Aplicativos",
        appsBody: "Abra a Store para encontrar e instalar aplicativos.",
        accountHeading: "Conta Raye",
        accountBody: "Abra Configurações para entrar ou criar uma conta Raye.",
        lookHeading: "Deixe o Raye do seu jeito",
        lookBody: "Escolha o layout da sua área de trabalho. Você pode mudá-lo, assim como o modo claro ou escuro, nas Configurações a qualquer momento.",
        lookEleven: "Estilo Windows 11",
        lookElevenLine: "Barra de tarefas centralizada, cantos arredondados, Configurações com lista lateral",
        lookTen: "Estilo Windows 10",
        lookTenLine: "Barra de tarefas à esquerda, cantos retos, Iniciar com blocos, guias no Gerenciador de Tarefas",
        helpHeading: "Obter ajuda",
        helpBody: "Encontre guias no manual ou pergunte à comunidade Raye no Discord.",
        helpDiscord: "Entrar no Discord do Raye",
        helpWebsite: "Visitar o site do Raye",
        helpHandbook: "Ler o manual",
        openSettings: "Abrir Configurações",
        openStore: "Abrir a Store",
        welcomeBack: "Voltar",
        welcomeNext: "Avançar",
        welcomeSkip: "Ignorar",
        welcomeSkipAll: "Ignorar tudo",
        welcomeFinish: "Concluir",
        welcomeSaveError: "Não foi possível salvar seu progresso. Tente novamente.",
        welcomeOpenError: "Não foi possível abrir esse destino."
    },
    it: {
        welcomeHeading: "Benvenuto in Raye",
        welcomeBody: "Completiamo la configurazione del PC. Puoi cercare driver e aggiornamenti, installare app, configurare un account Raye e scegliere l’aspetto del desktop.",
        driversHeading: "Driver",
        driversBody: "Cerca driver facoltativi per l’hardware, ad esempio per la scheda grafica.",
        updatesHeading: "Aggiornamenti",
        updatesBody: "Cerca aggiornamenti per mantenere il PC sicuro e aggiornato.",
        appsHeading: "App",
        appsBody: "Apri lo Store per trovare e installare app.",
        accountHeading: "Account Raye",
        accountBody: "Apri Impostazioni per accedere o creare un account Raye.",
        lookHeading: "Personalizza Raye",
        lookBody: "Scegli il layout del desktop. Puoi cambiarlo, insieme alla modalità chiara o scura, in qualsiasi momento in Impostazioni.",
        lookEleven: "Stile Windows 11",
        lookElevenLine: "Barra delle applicazioni centrata, angoli arrotondati, Impostazioni con elenco laterale",
        lookTen: "Stile Windows 10",
        lookTenLine: "Barra delle applicazioni a sinistra, angoli squadrati, Start con riquadri, schede in Gestione attività",
        helpHeading: "Ottieni assistenza",
        helpBody: "Trova le guide nel manuale o chiedi alla community di Raye su Discord.",
        helpDiscord: "Entra nel Discord di Raye",
        helpWebsite: "Visita il sito web di Raye",
        helpHandbook: "Leggi il manuale",
        openSettings: "Apri Impostazioni",
        openStore: "Apri lo Store",
        welcomeBack: "Indietro",
        welcomeNext: "Avanti",
        welcomeSkip: "Salta",
        welcomeSkipAll: "Salta tutto",
        welcomeFinish: "Fine",
        welcomeSaveError: "Impossibile salvare i progressi. Riprova.",
        welcomeOpenError: "Impossibile aprire questa destinazione."
    },
    hu: {
        welcomeHeading: "Üdvözli a Raye",
        welcomeBody: "Fejezzük be a számítógép beállítását. Kereshet illesztőprogramokat és frissítéseket, telepíthet alkalmazásokat, beállíthat egy Raye-fiókot, és kiválaszthatja az asztal megjelenését.",
        driversHeading: "Illesztőprogramok",
        driversBody: "Keressen választható illesztőprogramokat a hardveréhez, például a grafikus kártyához.",
        updatesHeading: "Frissítések",
        updatesBody: "Keressen frissítéseket, hogy a számítógép biztonságos és naprakész legyen.",
        appsHeading: "Alkalmazások",
        appsBody: "Nyissa meg az Áruházat alkalmazások kereséséhez és telepítéséhez.",
        accountHeading: "Raye-fiók",
        accountBody: "Nyissa meg a Beállításokat a bejelentkezéshez vagy Raye-fiók létrehozásához.",
        lookHeading: "Tegye a Raye-t a sajátjává",
        lookBody: "Válassza ki az asztal elrendezését. Ezt, valamint a világos vagy sötét módot bármikor módosíthatja a Beállításokban.",
        lookEleven: "Windows 11 stílus",
        lookElevenLine: "Középre igazított tálca, lekerekített sarkok, Beállítások oldalsó listával",
        lookTen: "Windows 10 stílus",
        lookTenLine: "Tálca balra igazítva, szögletes sarkok, Start csempékkel, lapok a Feladatkezelőben",
        helpHeading: "Segítség kérése",
        helpBody: "Útmutatókat talál a kézikönyvben, vagy kérdezze a Raye közösséget a Discordon.",
        helpDiscord: "Csatlakozás a Raye Discordhoz",
        helpWebsite: "A Raye webhelyének felkeresése",
        helpHandbook: "A kézikönyv elolvasása",
        openSettings: "Beállítások megnyitása",
        openStore: "Áruház megnyitása",
        welcomeBack: "Vissza",
        welcomeNext: "Tovább",
        welcomeSkip: "Kihagyás",
        welcomeSkipAll: "Az összes kihagyása",
        welcomeFinish: "Befejezés",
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

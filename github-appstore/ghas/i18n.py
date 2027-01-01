"""界面多语言（16 种）。

只覆盖「界面骨架」文案：导航、页面标题与副标题、搜索框、主要按钮。
应用自己的名字和简介不在这里 —— 那是数据，走离线模型翻译（见 translate.py）。

用法：
    from . import i18n
    i18n.t("nav.store")                  → 当前语言下的「发现」
    i18n.apply(widget_tree)              → 给带 i18n property 的控件重新上文字

设计上故意做得浅：语言包是纯 dict，缺键回退 en → zh，
加一门语言只要往 STRINGS 里补一列，不用改任何 UI 代码。
"""

from __future__ import annotations

LANGS: list[tuple[str, str, str]] = [
    ("zh", "中文（简体）", "简体中文"),
    ("en", "English", "English"),
    ("ja", "日本語", "日本語"),
    ("ko", "한국어", "한국어"),
    ("de", "Deutsch", "Deutsch"),
    ("fr", "Français", "Français"),
    ("es", "Español", "Español"),
    ("ru", "Русский", "Русский"),
    ("pt", "Português", "Português"),
    ("it", "Italiano", "Italiano"),
    ("nl", "Nederlands", "Nederlands"),
    ("tr", "Türkçe", "Türkçe"),
    ("pl", "Polski", "Polski"),
    ("vi", "Tiếng Việt", "Tiếng Việt"),
    ("th", "ไทย", "ไทย"),
    ("id", "Bahasa Indonesia", "Bahasa Indonesia"),
]
LANG_CODES = [code for code, _en, _native in LANGS]
DEFAULT_LANG = "zh"

# key → {lang: text}。没有的语言自动回退 en，再回退 zh。
STRINGS: dict[str, dict[str, str]] = {
    "brand.sub": {
        "zh": "开源应用商店", "en": "Open-source app store", "ja": "オープンソースアプリストア",
        "ko": "오픈소스 앱 스토어", "de": "Open-Source-App-Store", "fr": "Boutique d'applis open source",
        "es": "Tienda de apps de código abierto", "ru": "Магазин открытых приложений",
        "pt": "Loja de apps de código aberto", "it": "Store di app open source",
        "nl": "Open-source appstore", "tr": "Açık kaynak uygulama mağazası",
        "pl": "Sklep z aplikacjami open source", "vi": "Cửa hàng ứng dụng mã nguồn mở",
        "th": "ร้านแอปโอเพนซอร์ส", "id": "Toko aplikasi open source",
    },
    "nav.store": {
        "zh": "发现", "en": "Discover", "ja": "見つける", "ko": "탐색", "de": "Entdecken",
        "fr": "Découvrir", "es": "Descubrir", "ru": "Обзор", "pt": "Descobrir",
        "it": "Scopri", "nl": "Ontdekken", "tr": "Keşfet", "pl": "Odkrywaj",
        "vi": "Khám phá", "th": "ค้นพบ", "id": "Jelajahi",
    },
    "nav.search": {
        "zh": "搜索", "en": "Search", "ja": "検索", "ko": "검색", "de": "Suchen",
        "fr": "Rechercher", "es": "Buscar", "ru": "Поиск", "pt": "Pesquisar",
        "it": "Cerca", "nl": "Zoeken", "tr": "Ara", "pl": "Szukaj",
        "vi": "Tìm kiếm", "th": "ค้นหา", "id": "Cari",
    },
    "nav.library": {
        "zh": "我的应用", "en": "My apps", "ja": "マイアプリ", "ko": "내 앱", "de": "Meine Apps",
        "fr": "Mes applis", "es": "Mis apps", "ru": "Мои приложения", "pt": "Meus apps",
        "it": "Le mie app", "nl": "Mijn apps", "tr": "Uygulamalarım", "pl": "Moje aplikacje",
        "vi": "Ứng dụng của tôi", "th": "แอปของฉัน", "id": "Aplikasi saya",
    },
    "nav.publish": {
        "zh": "发布", "en": "Publish", "ja": "公開", "ko": "게시", "de": "Veröffentlichen",
        "fr": "Publier", "es": "Publicar", "ru": "Публикация", "pt": "Publicar",
        "it": "Pubblica", "nl": "Publiceren", "tr": "Yayınla", "pl": "Publikuj",
        "vi": "Đăng tải", "th": "เผยแพร่", "id": "Terbitkan",
    },
    "nav.settings": {
        "zh": "设置", "en": "Settings", "ja": "設定", "ko": "설정", "de": "Einstellungen",
        "fr": "Paramètres", "es": "Ajustes", "ru": "Настройки", "pt": "Configurações",
        "it": "Impostazioni", "nl": "Instellingen", "tr": "Ayarlar", "pl": "Ustawienia",
        "vi": "Cài đặt", "th": "การตั้งค่า", "id": "Pengaturan",
    },
    "page.store.sub": {
        "zh": "挑一个开源应用，直接拿到官方安装包",
        "en": "Pick an open-source app and get its official installer",
        "ja": "オープンソースアプリを選んで公式インストーラーを入手",
        "ko": "오픈소스 앱을 골라 공식 설치 파일을 받으세요",
        "de": "Wähle eine Open-Source-App und hole das offizielle Installationspaket",
        "fr": "Choisissez une appli open source et récupérez son installateur officiel",
        "es": "Elige una app de código abierto y obtén su instalador oficial",
        "ru": "Выберите открытое приложение и скачайте официальный установщик",
        "pt": "Escolha um app de código aberto e baixe o instalador oficial",
        "it": "Scegli un'app open source e scarica l'installer ufficiale",
        "nl": "Kies een open-source app en haal de officiële installer",
        "tr": "Bir açık kaynak uygulama seçin, resmi kurulum dosyasını indirin",
        "pl": "Wybierz aplikację open source i pobierz oficjalny instalator",
        "vi": "Chọn một ứng dụng mã nguồn mở và tải bộ cài chính thức",
        "th": "เลือกแอปโอเพนซอร์สแล้วรับตัวติดตั้งอย่างเป็นทางการ",
        "id": "Pilih aplikasi open source dan unduh penginstal resminya",
    },
    "page.search.sub": {
        "zh": "支持 stars:>1000、topic:rust 这类 GitHub 语法",
        "en": "Supports GitHub syntax such as stars:>1000 or topic:rust",
        "ja": "stars:>1000 や topic:rust などの GitHub 構文に対応",
        "ko": "stars:>1000, topic:rust 같은 GitHub 문법 지원",
        "de": "Unterstützt GitHub-Syntax wie stars:>1000 oder topic:rust",
        "fr": "Prend en charge la syntaxe GitHub : stars:>1000, topic:rust",
        "es": "Admite sintaxis de GitHub como stars:>1000 o topic:rust",
        "ru": "Поддерживает синтаксис GitHub: stars:>1000, topic:rust",
        "pt": "Aceita sintaxe do GitHub como stars:>1000 ou topic:rust",
        "it": "Supporta la sintassi di GitHub come stars:>1000 o topic:rust",
        "nl": "Ondersteunt GitHub-syntaxis zoals stars:>1000 of topic:rust",
        "tr": "stars:>1000, topic:rust gibi GitHub sözdizimini destekler",
        "pl": "Obsługuje składnię GitHuba, np. stars:>1000 lub topic:rust",
        "vi": "Hỗ trợ cú pháp GitHub như stars:>1000 hay topic:rust",
        "th": "รองรับไวยากรณ์ GitHub เช่น stars:>1000 หรือ topic:rust",
        "id": "Mendukung sintaks GitHub seperti stars:>1000 atau topic:rust",
    },
    "page.library.sub": {
        "zh": "下载队列与本机已安装", "en": "Download queue and installed apps",
        "ja": "ダウンロード待ちとインストール済み", "ko": "다운로드 대기열과 설치된 앱",
        "de": "Download-Warteschlange und installierte Apps",
        "fr": "File de téléchargement et applis installées",
        "es": "Cola de descargas y apps instaladas", "ru": "Очередь загрузок и установленные приложения",
        "pt": "Fila de downloads e apps instalados", "it": "Coda di download e app installate",
        "nl": "Downloadwachtrij en geïnstalleerde apps", "tr": "İndirme kuyruğu ve kurulu uygulamalar",
        "pl": "Kolejka pobierania i zainstalowane aplikacje", "vi": "Hàng đợi tải và ứng dụng đã cài",
        "th": "คิวดาวน์โหลดและแอปที่ติดตั้งแล้ว", "id": "Antrean unduhan dan aplikasi terpasang",
    },
    "page.publish.sub": {
        "zh": "把你的项目上架到这家商店", "en": "Put your own project on this store",
        "ja": "自分のプロジェクトをこのストアに並べる", "ko": "내 프로젝트를 이 스토어에 올리기",
        "de": "Stelle dein Projekt in diesem Store aus", "fr": "Mettez votre projet dans cette boutique",
        "es": "Publica tu proyecto en esta tienda", "ru": "Разместите свой проект в этом магазине",
        "pt": "Publique seu projeto nesta loja", "it": "Metti il tuo progetto in questo store",
        "nl": "Zet je project in deze store", "tr": "Projenizi bu mağazaya ekleyin",
        "pl": "Umieść swój projekt w tym sklepie", "vi": "Đưa dự án của bạn lên cửa hàng này",
        "th": "นำโปรเจกต์ของคุณขึ้นร้านนี้", "id": "Pasang proyek Anda di toko ini",
    },
    "page.settings.sub": {
        "zh": "外观、网络与下载偏好", "en": "Appearance, network and download preferences",
        "ja": "外観・ネットワーク・ダウンロード設定", "ko": "모양, 네트워크, 다운로드 설정",
        "de": "Aussehen, Netzwerk und Downloads", "fr": "Apparence, réseau et téléchargements",
        "es": "Apariencia, red y descargas", "ru": "Внешний вид, сеть и загрузки",
        "pt": "Aparência, rede e downloads", "it": "Aspetto, rete e download",
        "nl": "Uiterlijk, netwerk en downloads", "tr": "Görünüm, ağ ve indirme",
        "pl": "Wygląd, sieć i pobieranie", "vi": "Giao diện, mạng và tải xuống",
        "th": "รูปลักษณ์ เครือข่าย และการดาวน์โหลด", "id": "Tampilan, jaringan, dan unduhan",
    },
    "page.detail.sub": {
        "zh": "版本、说明与安装包", "en": "Versions, readme and installers",
        "ja": "バージョン・説明・インストーラー", "ko": "버전, 설명, 설치 파일",
        "de": "Versionen, Beschreibung und Installationspakete", "fr": "Versions, description et installateurs",
        "es": "Versiones, descripción e instaladores", "ru": "Версии, описание и установщики",
        "pt": "Versões, descrição e instaladores", "it": "Versioni, descrizione e installer",
        "nl": "Versies, beschrijving en installers", "tr": "Sürümler, açıklama ve kurulum dosyaları",
        "pl": "Wersje, opis i instalatory", "vi": "Phiên bản, mô tả và bộ cài",
        "th": "เวอร์ชัน คำอธิบาย และตัวติดตั้ง", "id": "Versi, deskripsi, dan penginstal",
    },
    "search.placeholder": {
        "zh": "  搜索 GitHub 应用，回车确认", "en": "  Search GitHub apps, press Enter",
        "ja": "  GitHub アプリを検索（Enter で確定）", "ko": "  GitHub 앱 검색, Enter로 확인",
        "de": "  GitHub-Apps suchen, Enter zum Bestätigen", "fr": "  Rechercher des applis GitHub, Entrée pour valider",
        "es": "  Buscar apps de GitHub, Enter para confirmar", "ru": "  Поиск приложений GitHub, Enter — подтвердить",
        "pt": "  Pesquisar apps do GitHub, Enter para confirmar", "it": "  Cerca app di GitHub, Invio per confermare",
        "nl": "  Zoek GitHub-apps, Enter om te bevestigen", "tr": "  GitHub uygulamalarında ara, Enter ile onayla",
        "pl": "  Szukaj aplikacji GitHub, Enter aby zatwierdzić", "vi": "  Tìm ứng dụng GitHub, Enter để xác nhận",
        "th": "  ค้นหาแอป GitHub กด Enter เพื่อยืนยัน", "id": "  Cari aplikasi GitHub, Enter untuk konfirmasi",
    },
    "btn.get": {
        "zh": "获取", "en": "Get", "ja": "入手", "ko": "받기", "de": "Holen",
        "fr": "Obtenir", "es": "Obtener", "ru": "Получить", "pt": "Obter",
        "it": "Ottieni", "nl": "Ophalen", "tr": "Al", "pl": "Pobierz",
        "vi": "Tải", "th": "รับ", "id": "Dapatkan",
    },
    "btn.installed": {
        "zh": "已安装", "en": "Installed", "ja": "インストール済み", "ko": "설치됨",
        "de": "Installiert", "fr": "Installé", "es": "Instalado", "ru": "Установлено",
        "pt": "Instalado", "it": "Installato", "nl": "Geïnstalleerd", "tr": "Kurulu",
        "pl": "Zainstalowano", "vi": "Đã cài", "th": "ติดตั้งแล้ว", "id": "Terpasang",
    },
    "btn.paused": {
        "zh": "已暂停", "en": "Paused", "ja": "一時停止", "ko": "일시정지",
        "de": "Pausiert", "fr": "En pause", "es": "En pausa", "ru": "Пауза",
        "pt": "Pausado", "it": "In pausa", "nl": "Gepauzeerd", "tr": "Duraklatıldı",
        "pl": "Wstrzymane", "vi": "Tạm dừng", "th": "หยุดชั่วคราว", "id": "Dijeda",
    },
    "btn.queued": {
        "zh": "等待中", "en": "Queued", "ja": "待機中", "ko": "대기 중",
        "de": "Wartet", "fr": "En attente", "es": "En cola", "ru": "В очереди",
        "pt": "Na fila", "it": "In coda", "nl": "In wachtrij", "tr": "Sırada",
        "pl": "W kolejce", "vi": "Đang chờ", "th": "รอดำเนินการ", "id": "Menunggu",
    },
    "btn.download": {
        "zh": "下载", "en": "Download", "ja": "ダウンロード", "ko": "다운로드",
        "de": "Herunterladen", "fr": "Télécharger", "es": "Descargar", "ru": "Скачать",
        "pt": "Baixar", "it": "Scarica", "nl": "Downloaden", "tr": "İndir",
        "pl": "Pobierz", "vi": "Tải xuống", "th": "ดาวน์โหลด", "id": "Unduh",
    },
    "btn.cancel": {
        "zh": "取消", "en": "Cancel", "ja": "キャンセル", "ko": "취소", "de": "Abbrechen",
        "fr": "Annuler", "es": "Cancelar", "ru": "Отмена", "pt": "Cancelar",
        "it": "Annulla", "nl": "Annuleren", "tr": "İptal", "pl": "Anuluj",
        "vi": "Hủy", "th": "ยกเลิก", "id": "Batal",
    },
    "btn.ok": {
        "zh": "确定", "en": "OK", "ja": "OK", "ko": "확인", "de": "OK",
        "fr": "OK", "es": "Aceptar", "ru": "ОК", "pt": "OK",
        "it": "OK", "nl": "OK", "tr": "Tamam", "pl": "OK",
        "vi": "OK", "th": "ตกลง", "id": "OK",
    },
    "lang.name": {
        "zh": "界面语言", "en": "Interface language", "ja": "表示言語", "ko": "인터페이스 언어",
        "de": "Oberflächensprache", "fr": "Langue de l'interface", "es": "Idioma de la interfaz",
        "ru": "Язык интерфейса", "pt": "Idioma da interface", "it": "Lingua dell'interfaccia",
        "nl": "Interfacetaal", "tr": "Arayüz dili", "pl": "Język interfejsu",
        "vi": "Ngôn ngữ giao diện", "th": "ภาษาของอินเทอร์เฟซ", "id": "Bahasa antarmuka",
    },
    "lang.hint": {
        "zh": "16 种语言可用。切换后立即生效，应用名与简介不翻译（那是数据，走离线模型）。",
        "en": "16 languages available. Takes effect immediately; app names and descriptions are data, translated by the offline model.",
        "ja": "16 言語に対応。すぐに反映されます。アプリ名と説明はデータなのでオフラインモデルで翻訳します。",
        "ko": "16개 언어 지원. 즉시 적용됩니다. 앱 이름과 설명은 데이터라 오프라인 모델로 번역합니다.",
        "de": "16 Sprachen verfügbar. Wirkt sofort; App-Namen und Beschreibungen sind Daten und werden vom Offline-Modell übersetzt.",
        "fr": "16 langues disponibles. Effet immédiat ; les noms et descriptions d'applis sont des données, traduites par le modèle hors ligne.",
        "es": "16 idiomas disponibles. Se aplica al instante; los nombres y descripciones son datos y los traduce el modelo sin conexión.",
        "ru": "Доступно 16 языков. Применяется сразу; названия и описания приложений — данные, их переводит офлайн-модель.",
        "pt": "16 idiomas disponíveis. Vale na hora; nomes e descrições são dados, traduzidos pelo modelo offline.",
        "it": "16 lingue disponibili. Ha effetto immediato; nomi e descrizioni sono dati, tradotti dal modello offline.",
        "nl": "16 talen beschikbaar. Werkt meteen; app-namen en beschrijvingen zijn data en worden door het offline model vertaald.",
        "tr": "16 dil mevcut. Anında uygulanır; uygulama adları ve açıklamaları veridir, çevrimdışı model çevirir.",
        "pl": "Dostępnych jest 16 języków. Działa od razu; nazwy i opisy aplikacji to dane, tłumaczone przez model offline.",
        "vi": "Hỗ trợ 16 ngôn ngữ. Có hiệu lực ngay; tên và mô tả ứng dụng là dữ liệu, do mô hình ngoại tuyến dịch.",
        "th": "มี 16 ภาษา มีผลทันที ชื่อและคำอธิบายแอปเป็นข้อมูล จะแปลด้วยโมเดลออฟไลน์",
        "id": "Tersedia 16 bahasa. Berlaku langsung; nama dan deskripsi aplikasi adalah data, diterjemahkan oleh model offline.",
    },
}

# 分类 chip 与区块标题：8 种常用语言手写，其余语言回退英文（t() 自动处理）。
_EXTRA: dict[str, dict[str, str]] = {
    "cat.all":        {"zh": "全部", "en": "All", "ja": "すべて", "ko": "전체", "de": "Alle",
                       "fr": "Tout", "es": "Todo", "ru": "Все"},
    "cat.dev":        {"zh": "开发工具", "en": "Developer", "ja": "開発ツール", "ko": "개발 도구",
                       "de": "Entwicklung", "fr": "Développement", "es": "Desarrollo", "ru": "Разработка"},
    "cat.ai":         {"zh": "AI 与模型", "en": "AI & models", "ja": "AI とモデル", "ko": "AI·모델",
                       "de": "KI & Modelle", "fr": "IA et modèles", "es": "IA y modelos", "ru": "ИИ и модели"},
    "cat.media":      {"zh": "影音媒体", "en": "Media", "ja": "メディア", "ko": "미디어",
                       "de": "Medien", "fr": "Médias", "es": "Multimedia", "ru": "Медиа"},
    "cat.office":     {"zh": "效率办公", "en": "Productivity", "ja": "仕事効率", "ko": "생산성",
                       "de": "Produktivität", "fr": "Productivité", "es": "Productividad", "ru": "Продуктивность"},
    "cat.system":     {"zh": "系统工具", "en": "System", "ja": "システム", "ko": "시스템",
                       "de": "System", "fr": "Système", "es": "Sistema", "ru": "Система"},
    "cat.network":    {"zh": "网络代理", "en": "Network", "ja": "ネットワーク", "ko": "네트워크",
                       "de": "Netzwerk", "fr": "Réseau", "es": "Red", "ru": "Сеть"},
    "cat.security":   {"zh": "安全隐私", "en": "Security", "ja": "セキュリティ", "ko": "보안",
                       "de": "Sicherheit", "fr": "Sécurité", "es": "Seguridad", "ru": "Безопасность"},
    "cat.design":     {"zh": "设计创意", "en": "Design", "ja": "デザイン", "ko": "디자인",
                       "de": "Design", "fr": "Design", "es": "Diseño", "ru": "Дизайн"},
    "cat.game":       {"zh": "游戏娱乐", "en": "Games", "ja": "ゲーム", "ko": "게임",
                       "de": "Spiele", "fr": "Jeux", "es": "Juegos", "ru": "Игры"},
    "cat.edu":        {"zh": "学习资源", "en": "Learning", "ja": "学習", "ko": "학습",
                       "de": "Lernen", "fr": "Apprentissage", "es": "Aprendizaje", "ru": "Обучение"},
    "sec.fresh":      {"zh": "刚刚上新", "en": "Just added", "ja": "新着", "ko": "새로 추가됨",
                       "de": "Neu dabei", "fr": "Nouveautés", "es": "Recién añadido", "ru": "Только что"},
    "sec.fresh.sub":  {"zh": "每 15 小时上架 2 个没出现过的应用",
                       "en": "Two brand-new apps every 15 hours",
                       "ja": "15 時間ごとに新しいアプリを 2 本追加",
                       "ko": "15시간마다 새로운 앱 2개 추가",
                       "de": "Alle 15 Stunden zwei neue Apps",
                       "fr": "Deux nouvelles applis toutes les 15 heures",
                       "es": "Dos apps nuevas cada 15 horas",
                       "ru": "Два новых приложения каждые 15 часов"},
    "sec.featured":   {"zh": "编辑精选", "en": "Editors' picks", "ja": "編集部の選定", "ko": "에디터 추천",
                       "de": "Redaktionstipps", "fr": "Sélection de la rédaction",
                       "es": "Selección del editor", "ru": "Выбор редакции"},
    "sec.featured.sub": {"zh": "挑出来的 16 个，每个都能下到官方安装包",
                         "en": "16 hand-picked apps, each with an official installer",
                         "ja": "厳選 16 本、すべて公式インストーラーあり",
                         "ko": "엄선한 16개, 모두 공식 설치 파일 제공",
                         "de": "16 handverlesene Apps, jede mit offiziellem Installer",
                         "fr": "16 applis choisies, chacune avec un installateur officiel",
                         "es": "16 apps escogidas, cada una con instalador oficial",
                         "ru": "16 отобранных приложений, у каждого официальный установщик"},
    "sec.all":        {"zh": "全部应用", "en": "All apps", "ja": "すべてのアプリ", "ko": "모든 앱",
                       "de": "Alle Apps", "fr": "Toutes les applis", "es": "Todas las apps",
                       "ru": "Все приложения"},
    "btn.refresh":    {"zh": "刷新", "en": "Refresh", "ja": "更新", "ko": "새로고침",
                       "de": "Aktualisieren", "fr": "Actualiser", "es": "Actualizar", "ru": "Обновить"},
"hero.title":     {"zh": "把 GitHub 变成你的应用商店",
                       "en": "Turn GitHub into your app store",
                       "ja": "GitHub をアプリストアに",
                       "ko": "GitHub을 앱 스토어로",
                       "de": "Mach GitHub zu deinem App-Store",
                       "fr": "Faites de GitHub votre boutique d'applis",
                       "es": "Convierte GitHub en tu tienda de apps",
                       "ru": "Превратите GitHub в магазин приложений"},
    "hero.sub":       {"zh": "浏览全球开发者的开源作品，挑版本、看说明、下载安装包 —— 全部直达仓库官方发布。",
                       "en": "Browse open-source work from developers worldwide: pick a version, read the notes, grab the installer — always from the official release.",
                       "ja": "世界中の開発者のオープンソースを眺め、バージョンを選び、説明を読み、公式リリースから入手。",
                       "ko": "전 세계 개발자의 오픈소스를 둘러보고 버전과 설명을 확인해 공식 릴리스에서 설치 파일을 받으세요.",
                       "de": "Stöbere in Open-Source-Projekten aus aller Welt: Version wählen, Hinweise lesen, Installer direkt aus dem offiziellen Release holen.",
                       "fr": "Parcourez les projets open source du monde entier : choisissez une version, lisez les notes, récupérez l'installateur depuis la release officielle.",
                       "es": "Explora proyectos de código abierto de todo el mundo: elige versión, lee las notas y descarga el instalador desde la release oficial.",
                       "ru": "Смотрите открытые проекты со всего мира: выбирайте версию, читайте описание, скачивайте установщик из официального релиза."},
    "hero.badge":     {"zh": "开源应用 · 收录 {total} 个 · 直达官方 Release",
                       "en": "Open source · {total} apps · straight to the official release",
                       "ja": "オープンソース · {total} 本 · 公式リリースへ直行",
                       "ko": "오픈소스 · {total}개 · 공식 릴리스로 바로",
                       "de": "Open Source · {total} Apps · direkt zum offiziellen Release",
                       "fr": "Open source · {total} applis · vers la release officielle",
                       "es": "Código abierto · {total} apps · directo a la release oficial",
                       "ru": "Открытый код · {total} приложений · прямо к релизу"},
    "hero.installed.unit": {"zh": "个应用已装到本地", "en": "apps installed here",
                       "ja": "本にインストール済み", "ko": "개 설치됨",
                       "de": "Apps lokal installiert", "fr": "applis installées",
                       "es": "apps instaladas", "ru": "приложений установлено"},
    "btn.look":       {"zh": "看看这个", "en": "Take a look", "ja": "見てみる", "ko": "살펴보기",
                       "de": "Ansehen", "fr": "Voir", "es": "Ver", "ru": "Посмотреть"},
    "side.status":    {"zh": "本地状态", "en": "Local status", "ja": "ローカル状態", "ko": "로컬 상태",
                       "de": "Lokaler Status", "fr": "État local", "es": "Estado local", "ru": "Локальный статус"},
    "side.none":      {"zh": "还没有安装应用", "en": "No apps installed yet", "ja": "まだインストールなし",
                       "ko": "설치된 앱 없음", "de": "Noch nichts installiert",
                       "fr": "Aucune appli installée", "es": "Ninguna app instalada", "ru": "Пока ничего не установлено"},
}
STRINGS.update(_EXTRA)


def current_language() -> str:
    try:
        from .context import ctx

        code = getattr(ctx().settings, "language", DEFAULT_LANG) or DEFAULT_LANG
    except Exception:  # noqa: BLE001
        code = DEFAULT_LANG
    return code if code in LANG_CODES else DEFAULT_LANG


def t(key: str, lang: str | None = None) -> str:
    """取一条界面文案。缺该语言 → 英文 → 中文 → 键名本身。"""
    code = lang or current_language()
    entry = STRINGS.get(key)
    if not entry:
        return key
    return entry.get(code) or entry.get("en") or entry.get("zh") or key


def language_label(code: str) -> str:
    for item in LANGS:
        if item[0] == code:
            return item[2]
    return code


def apply(widget, lang: str | None = None) -> None:
    """给子树里所有打了 i18n 标记的控件重新上文字。

    标记方式：widget.setProperty("i18n", "nav.store")；
    需要改 placeholder 的再加一个 i18nPh。
    """
    from PySide6.QtWidgets import QAbstractButton, QLabel, QLineEdit, QWidget

    code = lang or current_language()
    for child in widget.findChildren(QWidget):
        key = child.property("i18n")
        if key:
            text = t(str(key), code)
            if isinstance(child, (QLabel, QAbstractButton)):
                try:
                    child.setText(text)
                except Exception:  # noqa: BLE001
                    pass
        ph_key = child.property("i18nPh")
        if ph_key and isinstance(child, QLineEdit):
            child.setPlaceholderText(t(str(ph_key), code))


__all__ = ["LANGS", "LANG_CODES", "DEFAULT_LANG", "STRINGS", "apply", "current_language",
           "language_label", "t"]

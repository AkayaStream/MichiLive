"""References chromatiques pour les futures declinaisons de MichiLive.

Ce module est preparatoire : purple.qss conserve volontairement ses couleurs
originales. Aucune recoloration automatique n'est encore activee.
"""
PALETTES = {
    "purple": {
        "background": "#15131C",
        "surface": "#211B2D",
        "text": "#F5F2FA",
        "accent": "#65439A",
        "accent_hover": "#8158BC",
        "border": "#413254",
        "color_picker": {
            "border": "#A99BBE",
            "selected": "#A78BFA",
            "hover": "#EDE6FF",
        },
    },
    "red": {
        "background": "#111116",
        "surface": "#1E1E26",
        "text": "#F5F1F2",
        "accent": "#8F1D2C",
        "accent_hover": "#D93645",
        "border": "#383039",
        "color_picker": {
            "border": "#8E8188",
            "selected": "#D93645",
            "hover": "#FFADB5",
        },
    },
}

# Styles de la page Événements : violet inchangé, rouge préparé.
EVENTS_COLORS = {
    "purple": {
        "#C8B5EA": "#C8B5EA",
        "#AFA4C5": "#AFA4C5",
        "#E9E4F1": "#E9E4F1",
        "#292238": "#292238",
        "#514264": "#514264",
        "#9270C3": "#9270C3",
        "#69499B": "#69499B",
        "#FFFFFF": "#FFFFFF",
        "#3B2E50": "#3B2E50",
        "#776C85": "#776C85",
        "#211B2C": "#211B2C",
        "#342B42": "#342B42",
        "#17131F": "#17131F",
        "#443653": "#443653",
        "#493361": "#493361",
        "#30283F": "#30283F",
    },
    "red": {
        "#C8B5EA": "#E6B3BB",
        "#AFA4C5": "#B8A9AF",
        "#E9E4F1": "#F5F1F2",
        "#292238": "#292127",
        "#514264": "#60424A",
        "#9270C3": "#D93645",
        "#69499B": "#8F1D2C",
        "#FFFFFF": "#FFFFFF",
        "#3B2E50": "#3B252D",
        "#776C85": "#82747A",
        "#211B2C": "#211B20",
        "#342B42": "#403137",
        "#17131F": "#171317",
        "#443653": "#4A353B",
        "#493361": "#57252F",
        "#30283F": "#302329",
    },
}

STATUS_COLORS = {
    "purple": {"disconnected": "#E58B91", "checking": "#C8B5EA", "connecting": "#C8B5EA", "authorized": "#BBA1F0", "connected": "#7DD3A7", "error": "#F0A36B"},
    "red": {"disconnected": "#E58B91", "checking": "#E6B3BB", "connecting": "#E6B3BB", "authorized": "#D98D9B", "connected": "#7DD3A7", "error": "#F0A36B"},
}
CHAT_COLORS = {
    "purple": {"default_user": "#BBA1F0", "timestamp": "#9F94B2", "badge": "#AFA4C5", "text": "#E9E4F1", "first_bg": "#242039", "first_border": "#7862AB", "first_text": "#C5AEFF", "announcement_bg": "#292631"},
    "red": {"default_user": "#D98D9B", "timestamp": "#B0A1A7", "badge": "#B8A9AF", "text": "#F5F1F2", "first_bg": "#302127", "first_border": "#A64B5A", "first_text": "#F2B2BD", "announcement_bg": "#292327"},
}


# Trois variantes supplémentaires, construites sur les mêmes rôles chromatiques.
PALETTES['cyan'] = {'background': '#10191F', 'surface': '#1B2932', 'text': '#EDF8FA', 'accent': '#008FA3', 'accent_hover': '#17B5CA', 'border': '#35505B', 'color_picker': {'border': '#8E8188', 'selected': '#17B5CA', 'hover': '#C6E1E6'}}
EVENTS_COLORS['cyan'] = {'#C8B5EA': '#B6DCE3', '#AFA4C5': '#A7B7BA', '#E9E4F1': '#EDF8FA', '#292238': '#212829', '#514264': '#445A5E', '#9270C3': '#17B5CA', '#69499B': '#008FA3', '#FFFFFF': '#FFFFFF', '#3B2E50': '#26373A', '#776C85': '#82747A', '#211B2C': '#1A2022', '#342B42': '#323D3F', '#17131F': '#121718', '#443653': '#364649', '#493361': '#284D54', '#30283F': '#242E2F'}
STATUS_COLORS['cyan'] = {'disconnected': '#E58B91', 'checking': '#B6DCE3', 'connecting': '#B6DCE3', 'authorized': '#91CBD5', 'connected': '#7DD3A7', 'error': '#F0A36B'}
CHAT_COLORS['cyan'] = {'default_user': '#91CBD5', 'timestamp': '#9EB0B3', 'badge': '#A7B7BA', 'text': '#EDF8FA', 'first_bg': '#222D2F', 'first_border': '#5095A1', 'first_text': '#B6E5EE', 'announcement_bg': '#21292B'}
PALETTES['gold'] = {'background': '#171715', 'surface': '#292923', 'text': '#FAF5E9', 'accent': '#A67C3D', 'accent_hover': '#C79B52', 'border': '#514738', 'color_picker': {'border': '#8E8188', 'selected': '#C79B52', 'hover': '#E6DAC6'}}
EVENTS_COLORS['gold'] = {'#C8B5EA': '#E3D2B6', '#AFA4C5': '#BAB3A7', '#E9E4F1': '#FAF5E9', '#292238': '#292621', '#514264': '#5E5544', '#9270C3': '#C79B52', '#69499B': '#A67C3D', '#FFFFFF': '#FFFFFF', '#3B2E50': '#3A3326', '#776C85': '#82747A', '#211B2C': '#221F1A', '#342B42': '#3F3A32', '#17131F': '#181612', '#443653': '#494236', '#493361': '#544428', '#30283F': '#2F2B24'}
STATUS_COLORS['gold'] = {'disconnected': '#E58B91', 'checking': '#E3D2B6', 'connecting': '#E3D2B6', 'authorized': '#D5BC91', 'connected': '#7DD3A7', 'error': '#F0A36B'}
CHAT_COLORS['gold'] = {'default_user': '#D5BC91', 'timestamp': '#B3AB9E', 'badge': '#BAB3A7', 'text': '#FAF5E9', 'first_bg': '#2F2A22', 'first_border': '#A18350', 'first_text': '#EED9B6', 'announcement_bg': '#2B2721'}
PALETTES['sakura'] = {'background': '#1B1520', 'surface': '#2B202E', 'text': '#FFF0F7', 'accent': '#A93F78', 'accent_hover': '#E56AA6', 'border': '#68415C', 'color_picker': {'border': '#8E8188', 'selected': '#E56AA6', 'hover': '#E6C6D6'}}
EVENTS_COLORS['sakura'] = {'#C8B5EA': '#E7B2CD', '#AFA4C5': '#BAA7B1', '#E9E4F1': '#FFF0F7', '#292238': '#292125', '#514264': '#604251', '#9270C3': '#E56AA6', '#69499B': '#A93F78', '#FFFFFF': '#FFFFFF', '#3B2E50': '#3B2530', '#776C85': '#82747A', '#211B2C': '#221A1E', '#342B42': '#403139', '#17131F': '#181215', '#443653': '#4A3540', '#493361': '#58243F', '#30283F': '#30232A'}
STATUS_COLORS['sakura'] = {'disconnected': '#E58B91', 'checking': '#E7B2CD', 'connecting': '#E7B2CD', 'authorized': '#DA8CB4', 'connected': '#7DD3A7', 'error': '#F0A36B'}
CHAT_COLORS['sakura'] = {'default_user': '#DA8CB4', 'timestamp': '#B39EA9', 'badge': '#BAA7B1', 'text': '#FFF0F7', 'first_bg': '#302129', 'first_border': '#A74A79', 'first_text': '#EEB6D3', 'announcement_bg': '#2B2126'}

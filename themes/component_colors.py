"""Couleurs locales des widgets MichiLive, en complément de themes.palettes.

Ce module n'active aucun changement dynamique de thème.
"""
from themes.palettes import PALETTES

COMPONENT_COLORS = {
    "purple": {
        "#54DDA8": "#54DDA8",
        "#B48CFF": "#B48CFF",
        "#FFB65C": "#FFB65C",
        "#65C9F4": "#65C9F4",
        "#211B2C": "#211B2C",
        "#3B304B": "#3B304B",
        "#AFA4C5": "#AFA4C5",
        "#D9CBE9": "#D9CBE9",
        "#4D4857": "#4D4857",
        "#1C1725": "#1C1725",
        "#342B43": "#342B43",
        "#C9B9DC": "#C9B9DC",
        "#E58B91": "#E58B91",
        "#E9E4F1": "#E9E4F1",
        "#C8B5EA": "#C8B5EA",
        "#F0A36B": "#F0A36B",
        "#292238": "#292238",
        "#514264": "#514264",
        "#69499B": "#69499B",
        "#776C85": "#776C85",
        "#17131F": "#17131F",
        "#443653": "#443653",
        "#493361": "#493361",
        "#30283F": "#30283F",
    },
    "red": {
        "#54DDA8": "#54DDA8",
        "#B48CFF": "#E78A99",
        "#FFB65C": "#FFB65C",
        "#65C9F4": "#65C9F4",
        "#211B2C": "#1E1E26",
        "#3B304B": "#383039",
        "#AFA4C5": "#B7AEB8",
        "#D9CBE9": "#E4D6DE",
        "#4D4857": "#57505A",
        "#1C1725": "#19191F",
        "#342B43": "#383039",
        "#C9B9DC": "#D7B7C1",
        "#E58B91": "#E58B91",
        "#E9E4F1": "#F5F1F2",
        "#C8B5EA": "#E8B7C0",
        "#F0A36B": "#F0A36B",
        "#292238": "#29242B",
        "#514264": "#51414A",
        "#69499B": "#8F1D2C",
        "#776C85": "#81737C",
        "#17131F": "#151419",
        "#443653": "#40323A",
        "#493361": "#652634",
        "#30283F": "#30242B",
    },
}


ACTIVE_THEME = "purple"

def set_component_theme(theme):
    global ACTIVE_THEME
    ACTIVE_THEME = theme if theme in COMPONENT_COLORS else "purple"

def component_color(color, theme=None):
    """Retourne une couleur de composant ; repli sur le violet."""
    theme = theme or ACTIVE_THEME
    theme = theme if theme in PALETTES else "purple"
    return COMPONENT_COLORS.get(theme, COMPONENT_COLORS["purple"]).get(color, color)


def component_qss(qss, theme=None):
    """Résout les références chromatiques d'un bloc QSS local."""
    import re
    return re.sub(r"#[0-9a-fA-F]{6}\b", lambda m: component_color(m.group(0), theme), qss)

# Déclinaisons des styles locaux (les LED fonctionnelles gardent leurs couleurs).
COMPONENT_COLORS['cyan'] = {'#54DDA8': '#54DDA8', '#B48CFF': '#8FD5E2', '#FFB65C': '#FFB65C', '#65C9F4': '#65C9F4', '#211B2C': '#1B2932', '#3B304B': '#35505B', '#AFA4C5': '#AAB9BC', '#D9CBE9': '#D7E1E3', '#4D4857': '#57505A', '#1C1725': '#191E1F', '#342B43': '#35505B', '#C9B9DC': '#B9D1D5', '#E58B91': '#E58B91', '#E9E4F1': '#EDF8FA', '#C8B5EA': '#B9DFE6', '#F0A36B': '#F0A36B', '#292238': '#232B2C', '#514264': '#404F52', '#69499B': '#008FA3', '#776C85': '#81737C', '#17131F': '#141819', '#443653': '#323E40', '#493361': '#295962', '#30283F': '#252E2F'}
COMPONENT_COLORS['gold'] = {'#54DDA8': '#54DDA8', '#B48CFF': '#E2C38F', '#FFB65C': '#FFB65C', '#65C9F4': '#65C9F4', '#211B2C': '#292923', '#3B304B': '#514738', '#AFA4C5': '#BCB5AA', '#D9CBE9': '#E3DFD7', '#4D4857': '#57505A', '#1C1725': '#1F1D19', '#342B43': '#514738', '#C9B9DC': '#D5CBB9', '#E58B91': '#E58B91', '#E9E4F1': '#FAF5E9', '#C8B5EA': '#E6D5B9', '#F0A36B': '#F0A36B', '#292238': '#2C2923', '#514264': '#524B40', '#69499B': '#A67C3D', '#776C85': '#81737C', '#17131F': '#191714', '#443653': '#403B32', '#493361': '#624D29', '#30283F': '#2F2B25'}
COMPONENT_COLORS['sakura'] = {'#54DDA8': '#54DDA8', '#B48CFF': '#E48DB9', '#FFB65C': '#FFB65C', '#65C9F4': '#65C9F4', '#211B2C': '#2B202E', '#3B304B': '#68415C', '#AFA4C5': '#BCAAB3', '#D9CBE9': '#E4D6DD', '#4D4857': '#57505A', '#1C1725': '#1F191C', '#342B43': '#68415C', '#C9B9DC': '#D7B7C7', '#E58B91': '#E58B91', '#E9E4F1': '#FFF0F7', '#C8B5EA': '#E9B6D0', '#F0A36B': '#F0A36B', '#292238': '#2C2328', '#514264': '#524049', '#69499B': '#A93F78', '#776C85': '#81737C', '#17131F': '#191417', '#443653': '#403239', '#493361': '#662546', '#30283F': '#30242A'}

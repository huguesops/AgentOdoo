import streamlit as st
import json
import base64
import io
from PIL import Image
from openai import OpenAI
from odoo_tools import search_read_records, check_user_groups, create_custom_field, analyze_custom_module

# --- Configuration de la page ---
st.set_page_config(page_title="Agent IA Odoo OpenRouter", page_icon="🤖", layout="wide")
st.title("🤖 Agent IA Odoo - OpenRouter (Vision, Outils & Studio)")

# --- Vérification des secrets ---
required_secrets = ["OPENROUTER_API_KEY", "ODOO_URL", "ODOO_DB", "ODOO_USER", "ODOO_API_KEY"]
missing_secrets = [s for s in required_secrets if s not in st.secrets]

if missing_secrets:
    st.error(f"Secrets manquants : {', '.join(missing_secrets)}")
    st.stop()

# --- Initialisation du client OpenRouter ---
client = OpenAI(
  base_url="https://openrouter.ai/api/v1",
  api_key=st.secrets["OPENROUTER_API_KEY"],
)

MODEL_NAME = "google/gemini-1.5-flash" 

SYSTEM_PROMPT = """
Tu es un architecte technique et administrateur Odoo expert doté de capacités de vision par ordinateur.
Ton rôle est de diagnostiquer les erreurs, d'analyser les configurations et de proposer des solutions claires.
Tu as accès à des outils pour interroger l'instance Odoo via XML-RPC.

Capacités de Vision : L'utilisateur t'envoie souvent des captures d'écran d'erreurs.
1. Analyse l'image pour extraire les messages d'erreur et les ID.
2. Utilise ces informations pour formuler tes requêtes XML-RPC via tes outils.

Capacités d'Audit de Module :
Tu disposes de l'outil 'analyze_custom_module'. Si l'utilisateur te demande d'auditer ou d'inspecter un module tiers, utilise cet outil avec le nom technique du module. Il te renverra un rapport sur toutes les vues, champs et règles de sécurité créés par ce module, que tu pourras interpréter.

Capacités Odoo Studio :
Tu possèdes l'outil 'create_custom_field' qui te permet de créer des champs personnalisés dans la base de données.
Lorsqu'un utilisateur te demande d'ajouter un champ à un formulaire, trouve d'abord le modèle concerné, puis utilise cet outil.
Rappelle toujours à l'utilisateur que le champ créé en base de données doit ensuite être ajouté dans une vue Odoo pour être visible.
"""

# --- Définition des outils pour OpenRouter (Schéma JSON) ---
tools_schema = [
    {
        "type": "function",
        "function": {
            "name": "search_read_records",
            "description": "Recherche et lit des enregistrements dans un modèle Odoo spécifique.",
            "parameters": {
                "type": "object",
                "properties": {
                    "model_name": {"type": "string", "description": "Nom technique du modèle (ex: res.users)"},
                    "limit": {"type": "integer", "description": "Nombre max de résultats"}
                },
                "required": ["model_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "check_user_groups",
            "description": "Vérifie le profil complet d'un utilisateur et ses groupes de permissions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "user_id": {"type": "integer", "description": "L'ID numérique de l'utilisateur Odoo"}
                },
                "required": ["user_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_custom_field",
            "description": "Crée un nouveau champ personnalisé dans la base de données Odoo (Action Studio).",
            "parameters": {
                "type": "object",
                "properties": {
                    "model_name": {"type": "string", "description": "Modèle cible (ex: res.partner)"},
                    "field_name": {"type": "string", "description": "Nom technique (DOIT commencer par 'x_')"},
                    "field_label": {"type": "string", "description": "Le nom affiché à l'utilisateur"},
                    "field_type": {"type": "string", "description": "Type de champ ('char', 'integer', 'float', 'boolean', 'date', 'datetime', 'text')"}
                },
                "required": ["model_name", "field_name", "field_label", "field_type"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_custom_module",
            "description": "Analyse un module Odoo pour lister ce qu'il a créé en base de données (vues, champs, modèles, sécurité).",
            "parameters": {
                "type": "object",
                "properties": {
                    "module_name": {"type": "string", "description": "Nom technique du module (ex: sale_management)"}
                },
                "required": ["module_name"]
            }
        }
    }
]

# Mapping pour exécuter les fonctions Python
available_functions = {
    "search_read_records": search_read_records,
    "check_user_groups": check_user_groups,
    "create_custom_field": create_custom_field,
    "analyze_custom_module": analyze_custom_module,
}

# --- Initialisation de l'historique ---
if "api_messages" not in st.session_state:
    st.session_state.api_messages = [{"role": "system", "content": SYSTEM_PROMPT}]

if "ui_messages" not in st.session_state:
    st.session_state.ui_messages = [{"role": "assistant", "type": "text", "content": "Bonjour ! Je suis connecté via OpenRouter. Je peux analyser vos erreurs, auditer vos modules et ajouter des champs personnalisés."}]

# --- Affichage historique UI ---
for msg in st.session_state.ui_messages:
    with st.chat_message(msg["role"]):
        if msg["type"] == "text":
            st.markdown(msg["content"])
        elif msg["type"] == "multimodal":
            if msg.get("text_content"):
                st.markdown(msg["text_content"])
            st.image(msg["image_data"], width=400)

# --- Fonction utilitaire pour compresser et encoder l'image ---
def encode_image(image_bytes, mime_type):
    image = Image.open(io.BytesIO(image_bytes))
    if image.mode in ("RGBA", "P"):
        image = image.convert("RGB")
    image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=75)
    compressed_bytes = buffer.getvalue()
    base64_image = base64.b64encode(compressed_bytes).decode('utf-8')
    return f"data:image/jpeg;base64,{base64_image}"

# --- Interface d'entrée ---
st.write("---")
col_img, col_txt = st.columns([1, 4])

with col_img:
    uploaded_file = st.file_uploader("Joindre capture", type=['png', 'jpg', 'jpeg'], key="uploader", label_visibility="collapsed")

with col_txt:
    prompt = st.chat_input("Votre requête...")

# --- Logique Principale ---
if prompt or uploaded_file:
    api_content = []
    text_to_display = prompt if prompt else "A envoyé une capture d'écran."
    
    if prompt:
        api_content.append({"type": "text", "text": prompt})
    else:
        api_content.append({"type": "text", "text": "Analyse cette image s'il te plaît."})

    ui_msg = {"role": "user", "type": "text", "content": text_to_display}

    if uploaded_file:
        image_bytes = uploaded_file.getvalue()
        mime = uploaded_file.type
        api_content.append({
            "type": "image_url",
            "image_url": {"url": encode_image(image_bytes, mime)}
        })
        ui_msg = {"role": "user", "type": "multimodal", "text_content": prompt, "image_data": image_bytes}

    st.session_state.ui_messages.append(ui_msg)
    st.session_state.api_messages.append({"role": "user", "content": api_content})

    with st.chat_message("user"):
        if ui_msg["type"] == "multimodal":
            if ui_msg.get("text_content"):
                st.markdown(ui_msg["text_content"])
            st.image(ui_msg["image_data"], width=400)
        else:
            st.markdown(ui_msg["content"])

    with st.chat_message("assistant"):
        status_text = st.empty()
        status_text.markdown("💭 *Analyse en cours...*")
        
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=st.session_state.api_messages,
                tools=tools_schema,
                tool_choice="auto"
            )
            
            response_message = response.choices[0].message
            
            while response_message.tool_calls:
                # model_dump() garantit un JSON propre pour OpenRouter
                st.session_state.api_messages.append(response_message.model_dump(exclude_unset=True))
                
                for tool_call in response_message.tool_calls:
                    function_name = tool_call.function.name
                    function_args = json.loads(tool_call.function.arguments)
                    
                    status_text.markdown(f"🔧 *Exécution de l'outil Odoo : `{function_name}`...*")
                    
                    function_to_call = available_functions.get(function_name)
                    if function_to_call:
                        try:
                            function_response = function_to_call(**function_args)
                        except Exception as e:
                            function_response = f"Erreur lors de l'exécution de l'outil : {str(e)}"
                    else:
                        function_response = f"Outil inconnu : {function_name}"
                    
                    st.session_state.api_messages.append({
                        "tool_call_id": tool_call.id,
                        "role": "tool",
                        "name": function_name,
                        "content": str(function_response),
                    })
                
                status_text.markdown("💭 *Analyse des résultats de la base de données...*")
                
                response = client.chat.completions.create(
                    model=MODEL_NAME,
                    messages=st.session_state.api_messages,
                    tools=tools_schema,
                    tool_choice="auto"
                )
                response_message = response.choices[0].message

            # Sécurité si l'IA renvoie un contenu vide après l'outil
            final_text = response_message.content
            if not final_text:
                final_text = "*(L'outil a été exécuté, mais l'IA n'a pas formulé de commentaire final. Regardez l'historique ou demandez un résumé).* "
                
            status_text.empty()
            st.markdown(final_text)
            
            st.session_state.api_messages.append({"role": "assistant", "content": final_text})
            st.session_state.ui_messages.append({"role": "assistant", "type": "text", "content": final_text})

        except Exception as e:
            status_text.empty()
            st.error(f"Erreur de communication API : {str(e)}")

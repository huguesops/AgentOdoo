import streamlit as st
import json
import base64
from openai import OpenAI
from odoo_tools import search_read_records, check_user_groups

# --- Configuration de la page ---
st.set_page_config(page_title="Agent IA Odoo OpenRouter", page_icon="🤖", layout="wide")
st.title("🤖 Agent IA Odoo - OpenRouter (Vision & Outils)")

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

# Modèle à utiliser (Doit supporter Vision ET Tools)
# Exemples : google/gemini-1.5-flash, openai/gpt-4o-mini, anthropic/claude-3-haiku
MODEL_NAME = "z-ai/glm-5.3-flash" 

SYSTEM_PROMPT = """
Tu es un architecte technique et administrateur Odoo expert doté de capacités de vision par ordinateur.
Ton rôle est de diagnostiquer les erreurs, d'analyser les configurations et de proposer des solutions claires.
Tu as accès à des outils pour interroger l'instance Odoo (lecture seule) via XML-RPC.

Capacités de Vision : L'utilisateur t'envoie souvent des captures d'écran d'erreurs (comme 'product.product access denied').
1. Analyse l'image pour extraire les messages d'erreur et les ID (ex: id=919).
2. Utilise ces informations pour formuler tes requêtes XML-RPC via tes outils.
Sois concis, technique, et explique ce que tu as trouvé dans la base de données.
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
                    "model_name": {"type": "string", "description": "Nom technique du modèle (ex: res.users, ir.model.access)"},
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
    }
]

# Mapping pour exécuter les fonctions Python
available_functions = {
    "search_read_records": search_read_records,
    "check_user_groups": check_user_groups,
}

# --- Initialisation de l'historique ---
# api_messages : historique brut pour OpenRouter
if "api_messages" not in st.session_state:
    st.session_state.api_messages = [{"role": "system", "content": SYSTEM_PROMPT}]

# ui_messages : historique pour l'affichage Streamlit (plus facile à manipuler pour les images)
if "ui_messages" not in st.session_state:
    st.session_state.ui_messages = [{"role": "assistant", "type": "text", "content": "Bonjour ! Je suis connecté via OpenRouter. Envoyez une capture d'écran ou décrivez votre problème."}]

# --- Affichage historique UI ---
for msg in st.session_state.ui_messages:
    with st.chat_message(msg["role"]):
        if msg["type"] == "text":
            st.markdown(msg["content"])
        elif msg["type"] == "multimodal":
            if msg.get("text_content"):
                st.markdown(msg["text_content"])
            st.image(msg["image_data"], width=400)

# --- Fonction utilitaire pour l'image ---
def encode_image(image_bytes, mime_type):
    base64_image = base64.b64encode(image_bytes).decode('utf-8')
    return f"data:{mime_type};base64,{base64_image}"

# --- Interface d'entrée ---
st.write("---")
col_img, col_txt = st.columns([1, 4])

with col_img:
    uploaded_file = st.file_uploader("Joindre capture", type=['png', 'jpg', 'jpeg'], key="uploader", label_visibility="collapsed")

with col_txt:
    prompt = st.chat_input("Votre requête...")

# --- Logique Principale ---
if prompt or uploaded_file:
    # 1. Préparation du contenu pour l'API OpenRouter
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

    # Mise à jour des états
    st.session_state.ui_messages.append(ui_msg)
    st.session_state.api_messages.append({"role": "user", "content": api_content})

    # Affichage immédiat UI
    with st.chat_message("user"):
        if ui_msg["type"] == "multimodal":
            if ui_msg.get("text_content"):
                st.markdown(ui_msg["text_content"])
            st.image(ui_msg["image_data"], width=400)
        else:
            st.markdown(ui_msg["content"])

    # 2. Envoi à OpenRouter et gestion des outils (Function Calling Loop)
    with st.chat_message("assistant"):
        status_text = st.empty()
        status_text.markdown("💭 *Analyse en cours...*")
        
        try:
            # Premier appel à l'API
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=st.session_state.api_messages,
                tools=tools_schema,
                tool_choice="auto"
            )
            
            response_message = response.choices[0].message
            
            # Boucle tant que le modèle veut utiliser un outil
            while response_message.tool_calls:
                st.session_state.api_messages.append(response_message) # Ajout de la demande d'outil à l'historique
                
                for tool_call in response_message.tool_calls:
                    function_name = tool_call.function.name
                    function_args = json.loads(tool_call.function.arguments)
                    
                    status_text.markdown(f"🔧 *Exécution de l'outil Odoo : `{function_name}`...*")
                    
                    # Exécution de la fonction Python
                    function_to_call = available_functions.get(function_name)
                    if function_to_call:
                        try:
                            function_response = function_to_call(**function_args)
                        except Exception as e:
                            function_response = f"Erreur lors de l'exécution de l'outil : {str(e)}"
                    else:
                        function_response = f"Outil inconnu : {function_name}"
                    
                    # Ajout du résultat de l'outil à l'historique API
                    st.session_state.api_messages.append({
                        "tool_call_id": tool_call.id,
                        "role": "tool",
                        "name": function_name,
                        "content": str(function_response),
                    })
                
                status_text.markdown("💭 *Analyse des résultats de la base de données...*")
                
                # Deuxième appel à l'API avec le résultat de l'outil
                response = client.chat.completions.create(
                    model=MODEL_NAME,
                    messages=st.session_state.api_messages,
                    tools=tools_schema,
                    tool_choice="auto"
                )
                response_message = response.choices[0].message

            # Affichage de la réponse finale
            final_text = response_message.content
            status_text.empty() # Efface le texte de statut
            st.markdown(final_text)
            
            # Sauvegarde dans les historiques
            st.session_state.api_messages.append({"role": "assistant", "content": final_text})
            st.session_state.ui_messages.append({"role": "assistant", "type": "text", "content": final_text})

        except Exception as e:
            status_text.empty()
            st.error(f"Erreur de communication API : {str(e)}")

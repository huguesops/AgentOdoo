import streamlit as st
import google.generativeai as genai
from odoo_tools import search_read_records, check_user_groups

# Configuration de la page
st.set_page_config(page_title="Agent IA Odoo Support", page_icon="🤖", layout="centered")
st.title("🤖 Agent IA - Responsable Technique Odoo")

# Vérification des secrets (nécessaires pour Streamlit Community Cloud)
required_secrets = ["GEMINI_API_KEY", "ODOO_URL", "ODOO_DB", "ODOO_USER", "ODOO_API_KEY"]
missing_secrets = [s for s in required_secrets if s not in st.secrets]

if missing_secrets:
    st.error(f"Veuillez configurer ces variables dans vos secrets Streamlit : {', '.join(missing_secrets)}")
    st.info("Allez dans les 'Advanced settings' de votre app sur Streamlit Cloud pour les ajouter.")
    st.stop()

# Configuration Gemini
genai.configure(api_key=st.secrets["GEMINI_API_KEY"])

SYSTEM_PROMPT = """
Tu es un architecte technique et administrateur Odoo expert.
Ton rôle est de diagnostiquer les erreurs de droits d'accès, d'analyser les configurations et de proposer des solutions claires.
Tu as accès à des outils pour interroger l'instance Odoo (lecture seule pour le moment) via XML-RPC.
Lorsqu'un utilisateur décrit un problème technique ou mentionne un ID utilisateur (ex: ID 919), utilise systématiquement l'outil 'check_user_groups' ou 'search_read_records' pour vérifier son profil et la base de données AVANT de répondre.
Sois concis, technique, et explique ce que tu as trouvé dans la base de données.
"""

# Initialisation de la session de chat
if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "assistant", "content": "Bonjour ! Je suis connecté à votre instance Odoo. Comment puis-je vous aider aujourd'hui ? (Ex: 'Vérifie pourquoi l'utilisateur 919 n'a pas accès à la liste des dépenses')"}]

if "chat" not in st.session_state:
    # On utilise Gemini 1.5 Flash, très performant pour le Function Calling
    model = genai.GenerativeModel(
        model_name='gemini-1.5-flash',
        tools=[search_read_records, check_user_groups],
        system_instruction=SYSTEM_PROMPT
    )
    # enable_automatic_function_calling permet à Gemini d'exécuter l'outil et de lire le retour automatiquement
    st.session_state.chat = model.start_chat(enable_automatic_function_calling=True)

# Affichage des messages
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Zone de saisie
if prompt := st.chat_input("Décrivez votre problème Odoo..."):
    # Ajout du message utilisateur
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Réponse de l'IA
    with st.chat_message("assistant"):
        with st.spinner("Analyse et interrogation de l'instance Odoo..."):
            try:
                response = st.session_state.chat.send_message(prompt)
                st.markdown(response.text)
                st.session_state.messages.append({"role": "assistant", "content": response.text})
            except Exception as e:
                st.error(f"Une erreur est survenue lors de la communication avec l'IA ou Odoo : {str(e)}")

import xmlrpc.client
import streamlit as st

def get_odoo_connection():
    """Initialise et retourne la connexion XML-RPC à Odoo."""
    url = st.secrets["ODOO_URL"]
    db = st.secrets["ODOO_DB"]
    username = st.secrets["ODOO_USER"]
    password = st.secrets["ODOO_API_KEY"]

    common = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/common')
    uid = common.authenticate(db, username, password, {})
    
    if not uid:
        raise Exception("Échec de l'authentification Odoo. Vérifiez les identifiants.")
        
    models = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/object')
    return uid, models, db, password

def search_read_records(model_name: str, domain: list = None, fields: list = None, limit: int = 5) -> str:
    """
    Recherche et lit des enregistrements dans un modèle Odoo spécifique. Utile pour inspecter n'importe quelle table.
    
    Args:
        model_name: Le nom technique du modèle Odoo (ex: 'res.users', 'product.product', 'ir.model.access').
        domain: Liste de critères de recherche (ex: [['name', 'ilike', 'admin']]). Laissez vide pour tout lire.
        fields: Liste des champs à retourner. Laissez vide pour avoir tous les champs.
        limit: Nombre maximum d'enregistrements (défaut: 5, max recommandé: 20).
    """
    if domain is None:
        domain = []
    if fields is None:
        fields = []
        
    try:
        uid, models, db, password = get_odoo_connection()
        records = models.execute_kw(db, uid, password,
            model_name, 'search_read',
            [domain],
            {'fields': fields, 'limit': limit}
        )
        return str(records)
    except Exception as e:
        return f"Erreur XML-RPC sur {model_name} : {str(e)}"

def check_user_groups(user_id: int) -> str:
    """
    Vérifie le profil complet d'un utilisateur, incluant sa société active et la liste complète de ses groupes de permissions.
    C'est l'outil principal pour débugger les erreurs d'accès 'lire', 'écrire', 'créer'.
    
    Args:
        user_id: L'ID numérique de l'utilisateur Odoo (ex: 919).
    """
    try:
        uid, models, db, password = get_odoo_connection()
        
        # 1. Lire les infos de base de l'utilisateur
        user_data = models.execute_kw(db, uid, password, 'res.users', 'read', [[user_id]], 
                                      {'fields': ['name', 'login', 'company_id', 'groups_id']})
        
        if not user_data:
            return f"L'utilisateur avec l'ID {user_id} est introuvable."
            
        user = user_data[0]
        group_ids = user.get('groups_id', [])
        
        # 2. Récupérer les noms lisibles des groupes pour l'IA
        if group_ids:
            groups_data = models.execute_kw(db, uid, password, 'res.groups', 'search_read', 
                                            [[['id', 'in', group_ids]]], 
                                            {'fields': ['full_name']})
            group_names = [g['full_name'] for g in groups_data]
        else:
            group_names = []
            
        result = {
            "Utilisateur": user.get('name'),
            "Email/Login": user.get('login'),
            "Societe Active ID": user.get('company_id'),
            "Nombre de groupes": len(group_names),
            "Groupes": group_names
        }
        return str(result)
    except Exception as e:
        return f"Erreur lors de l'inspection de l'utilisateur : {str(e)}"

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
    Recherche et lit des enregistrements dans Odoo en tronquant les données trop lourdes.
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
        
        # --- Nettoyage des données (images, logos) ---
        for rec in records:
            keys_to_remove = [k for k in rec.keys() if 'image' in k or 'logo' in k or 'message' in k]
            for k in keys_to_remove:
                if rec[k]:
                    rec[k] = "[CONTENU BINAIRE TRONQUÉ POUR L'IA]"
                    
        result_str = str(records)
        
        # --- Sécurité de longueur (15 000 caractères max) ---
        max_length = 15000
        if len(result_str) > max_length:
            return result_str[:max_length] + "... [RÉSULTAT TRONQUÉ CAR TROP LONG]"
            
        return result_str

    except Exception as e:
        return f"Erreur XML-RPC sur {model_name} : {str(e)}"

def check_user_groups(user_id: int) -> str:
    """
    Vérifie le profil complet d'un utilisateur et ses groupes de permissions.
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

def create_custom_field(model_name: str, field_name: str, field_label: str, field_type: str) -> str:
    """
    Crée un nouveau champ personnalisé dans Odoo (équivalent de l'ajout d'un champ via Studio).
    """
    if not field_name.startswith('x_'):
        return "Erreur : Les champs personnalisés doivent obligatoirement commencer par 'x_'."
        
    try:
        uid, models, db, password = get_odoo_connection()
        
        # 1. Trouver l'ID du modèle cible
        model_ids = models.execute_kw(db, uid, password, 'ir.model', 'search', [[['model', '=', model_name]]])
        if not model_ids:
            return f"Erreur : Le modèle {model_name} n'existe pas."
            
        # 2. Créer le champ
        field_data = {
            'name': field_name,
            'field_description': field_label,
            'model_id': model_ids[0],
            'ttype': field_type,
            'state': 'manual' # Indique que c'est un champ créé manuellement (comme Studio)
        }
        
        new_field_id = models.execute_kw(db, uid, password, 'ir.model.fields', 'create', [field_data])
        return f"Succès ! Le champ {field_name} ({field_label}) a été créé avec l'ID {new_field_id} sur le modèle {model_name}. Note: Il doit maintenant être ajouté à une vue (ir.ui.view) pour être visible dans l'interface."
        
    except Exception as e:
        return f"Erreur lors de la création du champ : {str(e)}"

def analyze_custom_module(module_name: str) -> str:
    """
    Analyse l'empreinte d'un module dans la base de données Odoo.
    """
    try:
        uid, models, db, password = get_odoo_connection()
        
        # Utilisation de 'ilike' pour tolérer les erreurs de nommage de l'IA
        module_info = models.execute_kw(db, uid, password, 'ir.module.module', 'search_read', 
                                        [[['name', 'ilike', module_name]]], 
                                        {'fields': ['name', 'state', 'shortdesc', 'author', 'version'], 'limit': 1})
        
        if not module_info:
            return f"Aucun module contenant '{module_name}' n'a été trouvé sur l'instance."
        
        mod = module_info[0]
        exact_module_name = mod['name'] # On récupère le VRAI nom technique trouvé
        
        report = f"📊 Analyse du module : {exact_module_name} ({mod.get('shortdesc', '')})\n"
        report += f"Auteur : {mod.get('author', '')} | Version : {mod.get('version', '')} | État : {mod.get('state', '')}\n"
        
        # On utilise le vrai nom exact pour chercher l'empreinte
        domain = [['module', '=', exact_module_name]]
        records = models.execute_kw(db, uid, password, 'ir.model.data', 'search_read', 
                                    [domain], 
                                    {'fields': ['model', 'name']})
        
        if not records:
            return report + "\nAucun enregistrement de structure lié à ce module."
            
        footprint = {}
        for rec in records:
            m_type = rec['model']
            if m_type not in footprint:
                footprint[m_type] = 0
            footprint[m_type] += 1
            
        report += "\n--- Empreinte dans la base de données ---\n"
        
        translations = {
            'ir.model': 'Nouveaux Modèles (Tables)',
            'ir.model.fields': 'Nouveaux Champs (Colonnes)',
            'ir.ui.view': 'Vues (Écrans/Interfaces/Héritages)',
            'ir.actions.act_window': 'Actions de Fenêtres',
            'ir.ui.menu': 'Menus de Navigation',
            'ir.model.access': 'Règles de Sécurité (ACL)',
            'ir.rule': 'Règles d\'Enregistrement (Record Rules)'
        }
        
        for m_type, count in footprint.items():
            readable_name = translations.get(m_type, m_type)
            report += f"- {readable_name} : {count}\n"
            
        if 'ir.model' in footprint:
            model_records = [r['name'] for r in records if r['model'] == 'ir.model']
            report += f"\n💡 Détail des modèles créés : {', '.join(model_records)}\n"
            
        return report
        
    except Exception as e:
        return f"Erreur lors de l'analyse du module {module_name} : {str(e)}"

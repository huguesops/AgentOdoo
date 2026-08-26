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
        
        # --- NOUVEAU : Nettoyage des données ---
        for rec in records:
            # Retirer les champs binaires géants (images, logos, fichiers joints)
            keys_to_remove = [k for k in rec.keys() if 'image' in k or 'logo' in k or 'message' in k]
            for k in keys_to_remove:
                if rec[k]:  # S'il y a des données dedans
                    rec[k] = "[CONTENU BINAIRE TRONQUÉ POUR L'IA]"
                    
        # Convertir en texte
        result_str = str(records)
        
        # --- NOUVEAU : Sécurité de longueur (coupe à 15 000 caractères max) ---
        max_length = 15000
        if len(result_str) > max_length:
            return result_str[:max_length] + "... [RÉSULTAT TRONQUÉ CAR TROP LONG]"
            
        return result_str

    except Exception as e:
        return f"Erreur XML-RPC sur {model_name} : {str(e)}"

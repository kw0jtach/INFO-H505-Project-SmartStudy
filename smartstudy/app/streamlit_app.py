import streamlit as st
import requests
from google.cloud import storage
import time


st.set_page_config(page_title="My smartStudy Tutor")

st.title(" SmartStudy : Reading for the session ?")
st.write("Hi! I'm your study assistant. Feel free to ask me any questions about your course.")

# adresse de notre serveur FastAPI (server.py) avec le port 8080

API_URL = "http://localhost:8080/messages"

# Pour ne pas perdre le fil de la discussion, On garde les messages en mémoire pour la session en cours

if "session_id" not in st.session_state:
    st.session_state.session_id = "utilisateur_global"

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

    # on ajoute l'historique des discussions enregistrée dans MongoDB
    try:
        res = requests.get(f"http://localhost:8080/history?session_id={st.session_state.session_id}")
        if res.status_code == 200:
            st.session_state.chat_history = res.json().get("history", [])
    except Exception as e:
        st.error(f"Error occurred while fetching history: {e}")

#Affichage de la discussion
for msg in st.session_state.chat_history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

#discussion
if query := st.chat_input("Is something unclear? Don't hesitate to ask  !"):
    
    # On affiche ce que l'utilisateur écrit
    st.session_state.chat_history.append({"role": "user", "content": query})
    with st.chat_message("user"):
        st.markdown(query)

    with st.chat_message("assistant"):
        placeholder = st.empty()
        
        #le spinner  pour faire patienter pendant que le RAG cherche les chunks
        with st.spinner("Let me look into your notes... "):
            try:
                #On envoie la requête au backend du projet
                req_body = {
                    "text": query, 
                    "rag": True,
                    "session_id": st.session_state.session_id
                }
                res = requests.post(API_URL, json=req_body, timeout=45) 
                
                if res.status_code == 200:
                    ans = res.json().get("text", "I can't find an answer")
                else:
                    ans = "The server returned an error"
            
            except requests.exceptions.ConnectionError:
                ans = "Connection error !"
            except Exception as err:
                ans = f"Error has occurred : {err}"

        #pour rendre l'IA beaucoup plus vivante que d'afficher UN bloc d'un coup
        full_text = ""
        for word in ans.split():
            full_text += word + " "
            placeholder.markdown(full_text + "▌")
            time.sleep(0.04) 
        placeholder.markdown(full_text)

    # Sauvegarde de la réponse pour la session
    st.session_state.chat_history.append({"role": "assistant", "content": full_text})

#Sidebar 
with st.sidebar:
    st.subheader("control pannel")
    if st.button(" Reset the conversation "):
        try:
            # 1. On demande au serveur de supprimer l'historique dans MongoDB
            requests.delete(f"http://localhost:8080/history?session_id={st.session_state.session_id}")
            
            # 2. On vide l'historique local dans Streamlit
            st.session_state.chat_history = []
            
            # 3. On rafraîchit l'interface
            st.rerun()
        except Exception as e:
            st.error(f"Erreur lors du reset : {e}")
    
    st.divider()

    st.subheader(" Add notes ")
    uploaded_file = st.file_uploader("select PDF", type="pdf")

    if uploaded_file is not None:
        if st.button("send  "):
            with st.spinner("Downloading from Google Cloud..."):
                try:
                    # Connexion au bucket GCS 
                    client = storage.Client()
                    bucket = client.bucket("smartstudy-pdfs-kacper")

                    # On préfixe le nom du fichier par l'ID de la session 
                    # pour créer un "dossier" virtuel
                    blob = bucket.blob(f"{st.session_state.session_id}/{uploaded_file.name}")
                    
                    # Upload du fichier
                    blob.upload_from_file(uploaded_file)
                    
                    st.success(f"File '{uploaded_file.name}' sent !")
                    time.sleep(2)
                except Exception as e:
                    st.error(f"Error occurred while sending : {e}")

        st.divider()
    st.subheader(" My Documents ")
    
    # 1. On interroge le serveur pour récupérer la liste de NOS fichiers
    try:
        res = requests.get(f"http://localhost:8080/documents?session_id={st.session_state.session_id}")
        
        if res.status_code == 200:
            docs = res.json().get("documents", [])
            
            if not docs:
                st.info("No documents uploaded yet.")
            else:
                # 2. On affiche chaque document avec un bouton de suppression
                for doc in docs:
                    col1, col2 = st.columns([4, 1]) # Pour bien aligner le texte et le bouton
                    col1.write(f"📄 {doc}")
                    
                    if col2.button("🗑️", key=f"del_{doc}"):
                        # Si on clique, on appelle l'API de suppression du serveur
                        requests.delete(f"http://localhost:8080/documents?session_id={st.session_state.session_id}&filename={doc}")
                        st.rerun() # On rafraîchit la page pour faire disparaître le fichier
    except Exception as e:
        st.error("Cannot connect to server to fetch documents.")

    st.caption("Projet INFO-H505 - SmartStudy Cloud Agent")
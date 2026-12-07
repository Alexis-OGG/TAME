"""Module AI - Agent LLM unifié (local Ollama ou cloud via litellm).

Ce module expose la classe `Agent_AI`, une petite couche d'abstraction qui masque
la différence entre :
  * un modèle local servi par Ollama (par défaut `qwen3.5:4b`) ;
  * un pool de modèles cloud (Groq, puis Gemini en secours, puis Ollama en dernier
    recours) piloté par un `litellm.Router`.

Elle gère l'historique de conversation, le streaming de la réponse, les sorties
structurées (JSON Schema) et la boucle d'appel d'outils (function calling).

Exemple
-------
>>> agent = Agent_AI(type=True, systemprompt="Tu es concis.")
>>> reponse = agent.run("Bonjour", think=False)
"""

from ollama import chat, ChatResponse
import litellm 
from litellm import Router
import json
import os
import logging
logger = logging.getLogger(__name__)

def build_router() -> Router:
    model_list: list[dict] = []

    # 1. Groq ()
    if os.getenv("GROQ_API_KEY"):
        model_list.extend([
            {"model_name": "pool", "litellm_params": {"model": "groq/llama-3.3-70b-versatile", "tpm": 6000}},
            {"model_name": "pool", "litellm_params": {"model": "groq/openai/gpt-oss-120b", "tpm": 8000}},
            {"model_name": "pool", "litellm_params": {"model": "groq/openai/gpt-oss-20b", "tpm": 8000}},
        ])
    # 2. OpenAI
    if os.getenv("OPENAI_API_KEY"):
        model_list.extend([
            {"model_name": "pool", "litellm_params": {"model": "openai/gpt-4o-mini", "api_key": os.getenv("OPENAI_API_KEY")}},
            {"model_name": "secours", "litellm_params": {"model": "openai/gpt-4o", "api_key": os.getenv("OPENAI_API_KEY")}},
        ])

    # 3. Claude (Anthropic)
    if os.getenv("ANTHROPIC_API_KEY"):
        model_list.extend([
            {"model_name": "pool", "litellm_params": {"model": "anthropic/claude-3-5-haiku-latest", "api_key": os.getenv("ANTHROPIC_API_KEY")}},
            {"model_name": "secours", "litellm_params": {"model": "anthropic/claude-sonnet-4-5", "api_key": os.getenv("ANTHROPIC_API_KEY")}},
        ])

    # 4. Gemini (Google)
    if os.getenv("GEMINI_API_KEY"):
        model_list.append({
            "model_name": "secours",
            "litellm_params": {
                "model": "gemini/gemini-3.1-flash-lite",
                "api_key": os.getenv("GEMINI_API_KEY"),
            },
        })

    if not model_list:
        return None
        # raise RuntimeError("Aucun provider LLM configuré dans l'environnement (.env vide ou incomplet).")
        
    # Alias actifs
    active_aliases = {m["model_name"] for m in model_list}

    # Chaîne de repli dynamique selon les alias réellement disponibles
    fallbacks: list[dict] = []
    if "pool" in active_aliases:
        targets = [a for a in ("secours", "local") if a in active_aliases]
        if targets:
            fallbacks.append({"pool": targets})
    if "secours" in active_aliases and "local" in active_aliases:
        fallbacks.append({"secours": ["local"]})

    return Router(
        model_list=model_list,
        routing_strategy="usage-based-routing-v2",
        num_retries=3,
        allowed_fails=1,
        cooldown_time=20,
        fallbacks=fallbacks,
    )


ROUTER = build_router()


class Agent_AI:
    """Agent conversationnel avec historique, sorties structurées et appel d'outils.

    Le même objet sert deux backends, choisis avec `type` :
        * type=False (défaut) : CLOUD, via `litellm.Router` (cf. `__query_stream_cloud`)
        * type=True           : LOCAL, via Ollama (cf. `__query_stream_local`)

    Parameters
    ----------
    model : str | None
        Nom du modèle. Si None : "pool" (alias du Router) en cloud, "qwen3.5:4b" en local.
    systemprompt : str
        Message système placé en tête de l'historique (ignoré si chaîne vide).
    available_functions : dict[str, Callable]
        Table {nom_de_l_outil: fonction Python} utilisée pour exécuter les appels
        d'outils demandés par le LLM.
    tools : list
        Schémas des outils exposés au LLM (format function-calling).
    format : dict | None
        JSON Schema qui force une sortie structurée, ex. `MonModele.model_json_schema()`.
    type : bool
        ATTENTION au nom : True = backend LOCAL (Ollama), False = backend CLOUD.

    Attributes
    ----------
    messages : list[dict]
        Historique complet renvoyé au modèle à chaque tour (system, user, assistant, tool).
    options : dict
        Réservé, non utilisé pour l'instant.

    Notes
    -----
    * `available_functions={}` et `tools=[]` sont des valeurs par défaut mutables
      partagées entre instances : sans danger tant qu'elles ne sont pas modifiées.
    * Contrat des outils : en LOCAL, une fonction doit retourner un dict
      {"text": str, "images": list (optionnel)} ; en CLOUD, n'importe quelle valeur
      (convertie avec str()).
    """
    def __init__(self,model:str=None,systemprompt="",available_functions={},tools=[],format=None,type:bool=False):
        self.type=type
        self.options={}
        self.model=model
        self.systemprompt=systemprompt
        self.messages=[]
        self.tools=tools
        self.format=format
        if systemprompt !="":
            self.messages.append({'role': 'system', 'content': systemprompt})
        self.available_functions=available_functions

    def add_messages(self,role="user",content=None,images=None):
        """Ajoute un message à l'historique sans lancer de génération.

        Parameters
        ----------
        role : str
            "user", "assistant", "system" ou "tool".
        content : str | None
            Texte du message. Si vide/None, rien n'est ajouté.
        images : list | None
            Images jointes (utile pour les modèles multimodaux en local).
        """
        if content:
            item= {}
            item['role'] = role
            item['content']=content
            if images :
                item['images']=images
            self.messages.append(item)

    def run(self,message="",max_steps: int = 8,temperature=0.1,top_p=0.1,top_k=20,min_p=0,presence_penalty=0,seed=42,think=True,fonction_annulation=None):
        """Lance une génération et retourne le texte de la réponse finale.

        Aiguille vers le backend cloud ou local selon `self.type`.

        Parameters
        ----------
        message : str
            Message utilisateur ajouté à l'historique avant l'appel. Avec "" on réutilise
            l'historique tel quel (cas d'un `add_messages` préalable).
        max_steps : int
            Nombre max d'allers-retours LLM <-> outils. Cloud uniquement (ignoré en local).
        temperature, top_p, seed : float | int
            Paramètres d'échantillonnage. Les valeurs par défaut (0.1 / 0.1 / 42) donnent
            des réponses quasi déterministes, adaptées à l'extraction de données.
        top_k, min_p : int | float
            Utilisés en local uniquement (non transmis au Router cloud).
        presence_penalty : float
            Pénalité de présence (local et cloud).
        think : bool
            Active le mode raisonnement du modèle (reasoning_effort="medium" en cloud).
        fonction_annulation : Callable[[], bool] | None
            Callback appelé régulièrement ; si elle renvoie True, la génération est
            interrompue (ex. bouton « Annuler » d'une interface).

        Returns
        -------
        str
            Texte de la réponse finale. En cloud, "Nombre maximal d'étapes atteint" si
            `max_steps` est épuisé sans réponse finale.
        """
        if not self.type and ROUTER:
            return self.__query_stream_cloud(message,max_steps,temperature,top_p,top_k,min_p,presence_penalty,seed,think,fonction_annulation)
        else :
            return self.__query_stream_local(message,temperature,top_p,top_k,min_p,presence_penalty,seed,think,fonction_annulation)

    def __query_stream_local(self,message:str="",temperature=0.1,top_p=0.1,top_k=20,min_p=0,presence_penalty=0,seed=42,think=True,fonction_annulation=None):
        """Backend LOCAL : interroge Ollama en streaming avec boucle d'outils.

        Déroulé d'un tour :
            1. appel `chat(...)` en streaming ;
            2. accumulation des fragments `thinking`, `content` et `tool_calls` ;
            3. ajout du message assistant à l'historique ;
            4. s'il n'y a aucun appel d'outil -> fin ; sinon exécution de chaque outil,
               résultat réinjecté (rôle "tool") puis nouveau tour.

        Returns
        -------
        str
            Contenu de la dernière réponse du modèle.

        Notes
        -----
        La boucle `while True` n'a pas de limite de tours (contrairement au cloud) : un
        modèle qui rappelle indéfiniment un outil ne s'arrêterait que via
        `fonction_annulation`.
        """

        # Modèle par défaut du backend local.
        if self.model == None :
            model = 'qwen3.5:4b'
        else:
            model = self.model
        
        if message !="":
            self.messages.append({'role': 'user', 'content': message})
       
        #Boucle d'itération de l'IA
        # tools_list = list(self.available_functions.values()) if self.available_functions else None
        content = ''
        # Boucle agentique : on rappelle le modèle tant qu'il demande des outils.
        logger.info("===DEBUT Réponse en Streaming de l'IA Locale...===")
        while True:
            if fonction_annulation and fonction_annulation():
                break
            # Appel Ollama en streaming (les fragments arrivent via l'itérateur `response`).
            response: ChatResponse = chat(
                model=model,
                messages= self.messages,
                options= {
                        "temperature": temperature,
                        "top_p":top_p, 
                        "seed": seed,
                        'top_k':top_k,
                        'min_p':min_p,
                        'presence_penalty':presence_penalty},
                tools=self.tools,
                stream=True,
                think= think,
                format=self.format,
            )
            thinking = ''
            content = ''
            tool_calls = []

            done_thinking = False
            # accumulate the partial fields
            # Affichage en direct + accumulation du raisonnement, du texte et des appels d'outils.
            for chunk in response:
                if fonction_annulation and fonction_annulation():
                    break
                if chunk.message.thinking:
                    thinking += chunk.message.thinking
                    print(chunk.message.thinking, end='', flush=True)
                if chunk.message.content:
                    if not done_thinking:
                        done_thinking = True
                        print('\n')
                    content += chunk.message.content
                    print(chunk.message.content, end='', flush=True)
                if chunk.message.tool_calls:
                    tool_calls.extend(chunk.message.tool_calls)
                    print(chunk.message.tool_calls)

            # append accumulated fields to the messages
            # Mémorise le tour de l'assistant dans l'historique (indispensable pour le tour suivant).
            if thinking or content or tool_calls:
                self.messages.append({'role': 'assistant', 'thinking': thinking, 'content': content, 'tool_calls': tool_calls})

            # Aucun outil demandé = réponse finale, on sort de la boucle.
            if not tool_calls:
                break

            # Exécute chaque outil demandé et réinjecte son résultat dans l'historique (rôle 'tool').
            for tc in tool_calls:
                # if call.function.name == 'get_temperature':
                #     result = get_temperature(**call.function.arguments)

                if tc.function.name in self.available_functions:
                    print(f"Calling {tc.function.name} with arguments {tc.function.arguments}")
                    result = self.available_functions[tc.function.name](**tc.function.arguments)
                    args={'role': 'tool', 'tool_name': tc.function.name, 'content': str(result["text"])}
                    print(f"Result: \n")
                    print(result["text"])
                    if result.get("images",None):
                        args['images'] = result["images"]
                    self.messages.append(args)
                else:
                    self.messages.append({'role': 'tool', 'tool_name': tc.function.name, 'content': 'Unknown tool'})
        logger.info("===FIN Réponse en Streaming de l'IA Locale...===")
        return content
        
    def __query_stream_cloud(self,message: str="", max_steps: int = 8,temperature=0.1,top_p=0.1,top_k=20,min_p=0,presence_penalty=0,seed=42,think=True,fonction_annulation=None) -> str:
        """Backend CLOUD : interroge un `litellm.Router` en streaming avec boucle d'outils.

        Configuration du Router :
            * alias "pool"    : gpt-oss-120b, gpt-oss-20b et llama-3.3-70b (Groq),
                                répartis par `usage-based-routing-v2` selon les quotas TPM ;
            * alias "secours" : Gemini flash-lite ;
            * alias "local"   : Ollama qwen3.5:4b.
            * fallbacks en cascade : pool -> secours -> local.

        Si `self.format` est défini, il est converti en `response_format` JSON Schema
        strict (nom "Format_1").

        Returns
        -------
        str
            Réponse finale, ou "Nombre maximal d'étapes atteint".

        Notes
        -----
        * Le Router est recréé à chaque appel 
        * En cas d'exception dans un outil, le message d'erreur est renvoyé au LLM.
        * Les arguments `top_k` et `min_p` ne sont pas transmis (non supportés ici).
        """
        # Alias par défaut : le pool de modèles cloud défini dans le Router ci-dessous.
        if self.model == None :
            model = "pool"
        else:
            model = self.model
        if message : self.messages.append({"role": "user", "content": message})

        # Conversion du JSON Schema en `response_format` strict compatible API OpenAI/litellm.
        if self.format :
            format = {
                "type": "json_schema",
                "json_schema": {
                    "name": "Format_1", 
                    "strict": True,
                    "schema": self.format
                }
            }
        else :
            format = None
        logger.info("===DEBUT Réponse en Streaming de l'IA Cloud...===")
        # Boucle agentique bornée par `max_steps` (génération -> outils -> génération ...).
        for _ in range(max_steps):
            if fonction_annulation and fonction_annulation():
                break

            stream = ROUTER.completion(
                model=model, 
                messages=self.messages,
                tools=self.tools, 
                stream=True,
                temperature=temperature,
                top_p=top_p,
                presence_penalty=presence_penalty,
                seed=seed,
                reasoning_effort="medium" if think else None, 
                num_retries=5,
                timeout=60,
                response_format=format,
                allowed_openai_params=['presence_penalty']
                )
            chunks = []
            for chunk in stream:
                chunks.append(chunk)
                delta = chunk.choices[0].delta
                if delta.content:
                    print(delta.content, end="", flush=True)   # affichage en direct
    
            # Reconstruit le message complet (texte + appels d'outils) à partir des chunks
            msg = litellm.stream_chunk_builder(chunks, messages=self.messages).choices[0].message
            tool_calls = msg.tool_calls or []
    
            self.messages.append({
                "role": "assistant",
                "content": msg.content,
                "tool_calls": [tc.model_dump() for tc in tool_calls] or None,
            })
            # Pas d'appel d'outil = réponse finale.
            if not tool_calls:
                logger.info("===FIN Réponse en Streaming de l'IA Cloud...===")
                return msg.content or ""
    
            # Exécution des outils ; une erreur est renvoyée au LLM sous forme de texte.
            for tc in tool_calls:
                args = json.loads(tc.function.arguments or "{}")
                print(f"\n[outil] {tc.function.name}({args})")
                try:
                    result =  self.available_functions[tc.function.name](**args)
                except Exception as e:
                    result = f"Erreur : {e}"
                self.messages.append({"role": "tool", "tool_call_id": tc.id,
                                "name": tc.function.name, "content": str(result)})
        logger.info("===FIN Réponse en Streaming de l'IA Cloud...===")
        return "Nombre maximal d'étapes atteint"

# Test manuel : charge les clés API (.env) puis pose une question simple au backend cloud.
if __name__ == '__main__' :
    from dotenv import load_dotenv
    load_dotenv()
    print(ROUTER)
    
"""Module AI : agent LLM unifié (local Ollama ou cloud via litellm).

Ce module expose la classe `Agent_AI`, une petite couche d'abstraction qui masque
la différence entre :
  * un modèle local servi par Ollama (par défaut `qwen3.5:4b`) ;
  * un pool de modèles cloud (Groq, OpenAI, Anthropic, avec un alias de secours
    incluant Gemini) construit selon les clés d'API disponibles et piloté par un
    `litellm.Router`.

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
litellm.drop_params = True
import json
import os
import logging
logger = logging.getLogger(__name__)

def build_router() -> Router:
    """Construit le `litellm.Router` à partir des clés d'API présentes dans l'environnement.

    Modèles déclarés, par fournisseur :
        * `GROQ_API_KEY`      : alias "pool" (llama-3.3-70b-versatile, gpt-oss-120b,
                                gpt-oss-20b) ;
        * `OPENAI_API_KEY`    : alias "pool" (gpt-4o-mini) et "secours" (gpt-4o) ;
        * `ANTHROPIC_API_KEY` : alias "pool" (claude-3-5-haiku) et "secours"
                                (claude-sonnet-4-5) ;
        * `GEMINI_API_KEY`    : alias "secours" (gemini-3.1-flash-lite).

    La chaîne de repli est construite selon les alias disponibles : "pool" bascule
    vers "secours" (puis "local" s'il est défini). Le routage s'appuie sur
    `usage-based-routing-v2`, avec 3 tentatives, un échec toléré et 20 s de
    refroidissement.

    Returns
    -------
    litellm.Router | None
        Le Router configuré, ou None si aucune clé d'API n'est définie.
    """
    model_list: list[dict] = []

    # 1. Github Copilot
    copilot_enabled = os.getenv("GITHUB_COPILOT_ENABLED", "").lower() in {"1", "true", "yes"}
    if copilot_enabled:
        copilot_headers = {
            "editor-version": "vscode/1.96.0",
            "Copilot-Integration-Id": "vscode-chat",
        }
        model_list.extend([
            # Pool (priorité au modèle Free auto + repli léger)
            {"model_name": "pool", "litellm_params": {"model": "github_copilot/gpt-5.4-nano", "extra_headers": copilot_headers,"additional_drop_params": ["temperature", "top_p"]}},
            # Secours
            {"model_name": "secours", "litellm_params": {"model": "github_copilot/gpt-4.1", "extra_headers": copilot_headers}},
        ])
    # 2. Groq
    if os.getenv("GROQ_API_KEY"):
        model_list.extend([
            {"model_name": "pool", "litellm_params": {"model": "groq/llama-3.3-70b-versatile", "tpm": 6000}},
            {"model_name": "pool", "litellm_params": {"model": "groq/openai/gpt-oss-120b", "tpm": 8000}},
            {"model_name": "pool", "litellm_params": {"model": "groq/openai/gpt-oss-20b", "tpm": 8000}},
        ])
    # 3. OpenAI
    if os.getenv("OPENAI_API_KEY"):
        model_list.extend([
            {"model_name": "pool", "litellm_params": {"model": "openai/gpt-4o-mini", "api_key": os.getenv("OPENAI_API_KEY")}},
            {"model_name": "secours", "litellm_params": {"model": "openai/gpt-4o", "api_key": os.getenv("OPENAI_API_KEY")}},
        ])

    # 4. Claude (Anthropic)
    if os.getenv("ANTHROPIC_API_KEY"):
        model_list.extend([
            {"model_name": "pool", "litellm_params": {"model": "anthropic/claude-3-5-haiku-latest", "api_key": os.getenv("ANTHROPIC_API_KEY")}},
            {"model_name": "secours", "litellm_params": {"model": "anthropic/claude-sonnet-4-5", "api_key": os.getenv("ANTHROPIC_API_KEY")}},
        ])

    # 5. Gemini (Google)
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


# Router partagé, construit au chargement du module (None si aucune clé d'API cloud).
try:
    ROUTER = build_router()
except Exception as exc:
    logging.getLogger(__name__).warning("Router LiteLLM non initialisé au démarrage : %s", exc)
    ROUTER = None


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
        Backend utilisé : True = LOCAL (Ollama), False = CLOUD (litellm).

    Attributes
    ----------
    messages : list[dict]
        Historique complet renvoyé au modèle à chaque tour (system, user, assistant, tool).
    options : dict
        Dictionnaire d'options de l'agent (vide par défaut).

    Notes
    -----
    Contrat des outils : en LOCAL, une fonction doit retourner un dict
    {"text": str, "images": list (optionnel)} ; en CLOUD, n'importe quelle valeur
    (convertie avec str()).
    """
    def __init__(self,model:str=None,systemprompt="",available_functions={},tools=[],format=None,type:bool=False):
        """Initialise l'agent et son historique de conversation.

        Si `systemprompt` n'est pas vide, il est ajouté en tête de l'historique avec le
        rôle "system".

        Parameters
        ----------
        model : str | None, optional
            Nom du modèle (modèle par défaut du backend si None).
        systemprompt : str, optional
            Message système initial.
        available_functions : dict[str, Callable], optional
            Fonctions Python exécutables, indexées par nom d'outil.
        tools : list, optional
            Schémas des outils exposés au LLM.
        format : dict | None, optional
            JSON Schema de la sortie structurée.
        type : bool, optional
            True pour le backend local (Ollama), False pour le backend cloud.
        """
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

        Aiguille vers le backend cloud ou local selon `self.type`. Si le backend cloud
        est demandé mais qu'aucun Router n'est disponible (aucune clé d'API), la
        requête est traitée par le backend local.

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

        Les tours se répètent tant que le modèle demande des outils ; la boucle s'arrête
        aussi lorsque `fonction_annulation` renvoie True. Un outil inconnu reçoit la
        réponse "Unknown tool".

        Parameters
        ----------
        message : str
            Message utilisateur ajouté à l'historique avant l'appel ("" pour réutiliser
            l'historique tel quel).
        temperature, top_p, top_k, min_p, presence_penalty, seed
            Paramètres d'échantillonnage transmis à Ollama (`options`).
        think : bool
            Active le mode raisonnement du modèle.
        fonction_annulation : Callable[[], bool] | None
            Callback d'annulation, testé à chaque tour et à chaque fragment reçu.

        Returns
        -------
        str
            Contenu de la dernière réponse du modèle.
        """

        # Modèle par défaut du backend local.
        if self.model == None :
            model = 'qwen3.5:4b'
        else:
            model = self.model
        
        if message !="":
            self.messages.append({'role': 'user', 'content': message})
       
        # Boucle d'itération de l'IA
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

        Le modèle par défaut est l'alias "pool" du Router global `ROUTER` (cf.
        `build_router`), dont la chaîne de repli bascule vers l'alias "secours".

        Si `self.format` est défini, il est converti en `response_format` JSON Schema
        strict (nom "Format_1").

        Chaque tour : génération en streaming, reconstruction du message complet, puis
        exécution des éventuels outils ; leur résultat (ou le message d'erreur en cas
        d'exception) est renvoyé au LLM sous forme de texte.

        Parameters
        ----------
        message : str
            Message utilisateur ajouté à l'historique avant l'appel ("" pour réutiliser
            l'historique tel quel).
        max_steps : int
            Nombre maximal d'allers-retours LLM <-> outils.
        temperature, top_p, presence_penalty, seed
            Paramètres d'échantillonnage transmis au Router.
        top_k, min_p
            Acceptés pour symétrie avec le backend local ; non transmis au Router.
        think : bool
            Si True, `reasoning_effort="medium"`.
        fonction_annulation : Callable[[], bool] | None
            Callback d'annulation, testé avant chaque génération.

        Returns
        -------
        str
            Réponse finale, ou "Nombre maximal d'étapes atteint" si `max_steps` est
            épuisé ou si la génération est annulée.
        """
        # Alias par défaut : le pool de modèles cloud défini dans `build_router()`.
        model = "pool" if self.model is None else self.model
        print(model)
        if message:
            self.messages.append({"role": "user", "content": message})

        # Évite de masquer le builtin `format` et prépare le schéma si demandé.
        response_format = None
        if self.format:
            response_format = {
                "type": "json_schema",
                "json_schema": {
                    "name": "Format_1",
                    "schema": self.format,
                },
            }

        reasoning_effort = "medium" if think else None
        # Détection simple si le modèle cible est un alias Copilot sans autre provider
        is_copilot_only = model in {"copilot", "copilot_plus"}

        logger.info("===DEBUT Réponse en Streaming de l'IA Cloud...===")
        for _ in range(max_steps):
            if fonction_annulation and fonction_annulation():
                break

            kwargs: dict = {
                "model": model,
                "messages": self.messages,
                "tools": self.tools,
                "stream": True,
                "presence_penalty": presence_penalty,
                "seed": seed,
                "timeout": 60,
                "response_format": response_format,
                "allowed_openai_params": ["presence_penalty"],
            }

            if reasoning_effort is not None:
                kwargs["reasoning_effort"] = reasoning_effort

            kwargs["temperature"] = temperature
            # N'envoie top_p que si le raisonnement n'est pas actif (évite UnsupportedParamsError
            # sur gpt-5.6-luna / github_copilot) et si la valeur est explicite.
            if reasoning_effort is None and not is_copilot_only and top_p is not None:
                kwargs["top_p"] = top_p

            # Si self.tools est vide, évitez de passer tools=None/[] si certains backends le refusent
            if not self.tools:
                kwargs.pop("tools", None)

            stream = ROUTER.completion(**kwargs)
            chunks = []
            for chunk in stream:
                chunks.append(chunk)
                delta = chunk.choices[0].delta
                if delta.content:
                    print(delta.content, end="", flush=True)

            if not chunks:
                logger.warning("Flux vide reçu du Router.")
                return ""

            msg = litellm.stream_chunk_builder(chunks, messages=self.messages).choices[0].message
            tool_calls = msg.tool_calls or []

            self.messages.append({
                "role": "assistant",
                "content": msg.content,
                "tool_calls": [tc.model_dump() for tc in tool_calls] or None,
            })

            if not tool_calls:
                logger.info("===FIN Réponse en Streaming de l'IA Cloud...===")
                return msg.content or ""

            for tc in tool_calls:
                args = json.loads(tc.function.arguments or "{}")
                print(f"\n[outil] {tc.function.name}({args})")
                try:
                    result = self.available_functions[tc.function.name](**args)
                except Exception as e:
                    result = f"Erreur : {e}"
                self.messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": tc.function.name,
                    "content": str(result),
                })

        logger.info("===FIN Réponse en Streaming de l'IA Cloud...===")
        return "Nombre maximal d'étapes atteint"

# Test manuel : charge les clés API (.env) puis pose une question simple au backend cloud.
if __name__ == '__main__' :
    from dotenv import load_dotenv
    load_dotenv()
    print(ROUTER)
    
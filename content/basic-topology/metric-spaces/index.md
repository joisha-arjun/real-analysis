+++
title = "Metric Spaces"
template = "page.html"
weight = 10
[extra]
book_id = "basic-topology.metric-spaces"
number = "2.1"
source = "latex/02Topology.tex"
+++

{% <book.definition label="basic-topology.metric-spaces.metric-space"> %}
A set $X$ equipped with the $d(x, y) : X \times X \to \mathbb{R}&#95;{\geq 0}$ is said to be a <dfn>metric space</dfn>{{ <book.index anchor="idx-basic-topology-metric-space" /> }} if
$\forall x, y, z \in X,$

{% <book.bullet_list> %}
{% <book.list_item> %}
$d(x, y) = 0 \iff x = y$
{% </book.list_item> %}
{% <book.list_item> %}
$d(x, y) = d(x, y)$
{% </book.list_item> %}
{% <book.list_item> %}
$d(x, z) \leq d(x, y) + d(y, z).$
{% </book.list_item> %}
{% </book.bullet_list> %}

Furthermore, a function satisfying these properties is said to be a <dfn>distance function</dfn>{{ <book.index anchor="idx-basic-topology-distance-function" /> }}, and the elements of $X$ are often called points.
{% </book.definition> %}

{% <book.definition label="basic-topology.metric-spaces.limit-point"> %}
Let $X$ be a metric space{{ <book.index anchor="idx-basic-topology-metric-space-2" /> }} and $A \subseteq X.$ Then we say $x$ is a <dfn>limit point</dfn>{{ <book.index anchor="idx-basic-topology-limit-point" /> }} of A if for all open neighborhoods $U \ni x,$ $(U \cap A) \ {x} \neq \varnothing.$
{% </book.definition> %}

{% <book.exercise label="basic-topology.metric-spaces.limit-points"> %}
Compute the set of limit points{{ <book.index anchor="idx-basic-topology-limit-point-2" /> }} of the
following subsets of $\mathbb{R}$:

$$
\begin{aligned}
\text{(a)}\quad & \mathbb{Z}
&\qquad \text{(e)}\quad & \mathbb{Q} \\\\
\text{(b)}\quad & \varnothing
&\qquad \text{(f)}\quad & \mathbb{R}\setminus\mathbb{Q} \\\\
\text{(c)}\quad & \lbrace 1\rbrace
&\qquad \text{(g)}\quad & \lbrace x\in\mathbb{R}\mid x^2\in\mathbb{Z}\rbrace  \\\\
\text{(d)}\quad & [1,2)
&\qquad \text{(h)}\quad & \lbrace \frac{1}{n}\mid n\in\mathbb{Z}&#95;{>0}\rbrace .
\end{aligned}
$$
{% </book.exercise> %}

{% <book.definition label="basic-topology.metric-spaces.closure"> %}
Let $A \subseteq X.$ The <dfn>closure</dfn>{{ <book.index anchor="idx-basic-topology-closure" /> }} of A is

$$
\overline{A}
= \bigcap&#95;{\substack{C\supseteq A\\\\ C\text{ closed}}} C.
$$
{% </book.definition> %}

{% <book.proposition label="basic-topology.metric-spaces.proposition-1"> %}
$\overline{A} \supseteq A$.
Furthermore, $\overline{A}$ is closed.
{% </book.proposition> %}

{% <book.proposition label="basic-topology.metric-spaces.metric-space-2"> %}
Let $X$ be a metric space{{ <book.index anchor="idx-basic-topology-metric-space-3" /> }} and $A \subseteq X.$ Define $B \subseteq X$ to be the set of limit points{{ <book.index anchor="idx-basic-topology-limit-point-3" /> }} of $A.$ Then,

$$
\overline{A} = A \cup B.
$$

{{ <book.index anchor="idx-basic-topology-closure-2" /> }}
{% </book.proposition> %}

{% <book.proof title="Proof"> %}
Let $x \in \overline{A}$, and suppose $x \notin A$.
If $x \notin B$, there exists $\varepsilon > 0$ such
that $B&#95;\varepsilon(x) \cap A = \varnothing$.
Then $X \setminus B&#95;\varepsilon(x)$ is a closed set
containing $A$ but not $x$, contrary to the definition
of $\overline{A}$.
Thus $\overline{A} \subseteq A \cup B$.

Conversely, let $x \in A \cup B$ and suppose $x \notin A,$
and let $C$ be any closed set containing $A$.
Since $x$ is a limit point of $A$, we have

$$
B&#95;\varepsilon(x) \cap C \ne \varnothing
$$

for every $\varepsilon > 0$.
Hence $x \in C$, otherwise
$X \setminus C$ would not be open.
It follows that
$B \subseteq \overline{A},$ and subsequently $A \cup B \subseteq \overline{A}$.
{% </book.proof> %}

{% <book.theorem label="basic-topology.metric-spaces.theorem-1"> %}
Let $X$ be a metric space and $E \subseteq Y \subseteq X$.
Then $E$ is open in $Y$ if and only if $E = G \cap Y$ for some open subset $G$ of $X$.
{% </book.theorem> %}

{% <book.proof title="Proof"> %}
Suppose $E \subseteq Y$ open.
Then for all $x \in E$, there exists
$\varepsilon&#95;x > 0$ such that
$B&#95;{\varepsilon&#95;x}(x) \cap Y \subseteq E$.
Put

$$
G = \bigcup&#95;{x \in E} B&#95;{\varepsilon&#95;x}(x).
$$

Clearly, $G$ is open in $X$.
Furthermore, for all $x \in E, x \in B&#95;{\varepsilon&#95;x}(x)$,
so we have

$$
E = \bigcup&#95;{x \in E}
\bigl(B&#95;{\varepsilon&#95;x}(x) \cap Y\bigr)
= G \cap Y.
$$

Conversely, suppose there exists $G \subseteq X$ open such that $E = G \cap Y.$
For all $x \in E$, there exists $\varepsilon > 0$
such that $B&#95;\varepsilon(x) \subseteq G$.
Thus

$$
B&#95;\varepsilon(x) \cap Y \subseteq G \cap Y = E,
$$

so $E$ is open in $Y$.
{% </book.proof> %}

{% <book.remark label="basic-topology.metric-spaces.remark-1"> %}
See Definition {{ <book.ref label="def:metric-space" /> }}.
{% </book.remark> %}

# Flow diagram

![Call flow](flow_diagram.png)

The same graph as LangGraph sees it (three agents plus the human handoff):

```mermaid
graph LR
    S([start]) --> C[calling_agent]
    C -- "1 or 3" --> D[detail_agent]
    C -- "2 / no answer / wrong key / urgent / do not call" --> X[decision_agent]
    D --> X
    X -- "urgent or unclear" --> H[human_handoff]
    X -- "booked or released" --> E([end])
    H -- "slot was full" --> H
    H --> E
```

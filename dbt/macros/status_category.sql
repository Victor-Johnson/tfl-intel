{# Single definition of how a TfL status description affects the metrics. #}
{% macro status_category(description) -%}
case
    when lower(trim({{ description }})) = 'good service' then 'good'
    when lower(trim({{ description }})) = 'service closed' then 'closed'
    when lower(trim({{ description }})) in ('planned closure', 'part closure')
        then 'planned'
    else 'unplanned'
end
{%- endmacro %}

{# Worst status wins: unplanned > planned > closed > good. #}
{% macro disruption_priority(description) -%}
case {{ status_category(description) }}
    when 'good' then 0
    when 'closed' then 10
    when 'planned' then 50
    else
        case
            when lower({{ description }}) like '%suspend%' then 90
            when lower({{ description }}) like '%severe%' then 80
            when lower({{ description }}) like '%minor%' then 70
            else 60
        end
end
{%- endmacro %}

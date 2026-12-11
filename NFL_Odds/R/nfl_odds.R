library(dplyr)
library(tidyr)
library(readr)
library(janitor)
library(nflreadr)
library(httr)
library(jsonlite)
library(glue)
library(lubridate)

get_odds_api <- function(sport = "americanfootball_nfl", 
                         apiKey = Sys.getenv("ODDS_API_KEY"), 
                         regions = "us,us2",
                         markets = "spreads", 
                         year = nflreadr::get_current_season(roster = TRUE), 
                         oddsFormat = "american"){

  # Capture one consistent cutoff time for the entire API pull. Games at or
  # after kickoff are excluded so in-game/live lines never enter the model.
  pipeline_started_utc <- lubridate::now(tzone = "UTC")
  
  load_reg_schedule <- function(yr) {
    tryCatch(
      nflreadr::load_schedules(seasons = yr) |>
        filter(game_type == "REG") |>
        mutate(gameday = as_date(gameday)) |>
        filter(!is.na(gameday)),
      error = function(e) data.frame()
    )
  }

  reg_games   <- load_reg_schedule(year)
  active_year <- year
  if (nrow(reg_games) == 0) {
    active_year <- year - 1L
    message("No regular-season schedule data for season ", year,
            ". Falling back to season ", active_year, ".")
    reg_games <- load_reg_schedule(active_year)
    if (nrow(reg_games) == 0) {
      message("No regular-season schedule data available for season ", active_year,
              " either. Exiting gracefully.")
      return(invisible(NULL))
    }
  }

  schedule_summary <- reg_games |>
    summarise(first_game_date = min(gameday)) |>
    mutate(
      first_game_weekday = wday(first_game_date, week_start = 1),
      days_back_to_wednesday = case_when(
        first_game_weekday >= 3 ~ first_game_weekday - 3,
        first_game_weekday < 3 ~ first_game_weekday + 4
      ),
      week_one_wednesday = first_game_date - days(days_back_to_wednesday)
    )

  if (is.na(schedule_summary$first_game_date) || is.infinite(schedule_summary$first_game_date)) {
    message("No regular-season schedule data is available for season ", active_year,
            ". The script cannot determine week numbers during the off-season.")
    return(invisible(NULL))
  }

  week_one_wednesday <- schedule_summary |> pull(week_one_wednesday)
  
  url <- glue::glue("https://api.the-odds-api.com/v4/sports/{sport}/odds/?apiKey={apiKey}&regions={regions}&markets={markets}&oddsFormat={oddsFormat}")
  
  response <- httr::GET(url, httr::add_headers(
    'Accept' = 'application/json',
    'Authorization' = apiKey))
  
  if (httr::status_code(response) != 200) {
    print(paste0("Request failed with status ", httr::status_code(response)))
  }
  
  extracted_data <- httr::content(response, "text", encoding = "UTF-8")
  api_data <- jsonlite::fromJSON(extracted_data, flatten = TRUE)

  if (!is.data.frame(api_data)) {
    api_msg <- if (is.list(api_data) && !is.null(api_data$message)) api_data$message else paste("received object of class:", paste(class(api_data), collapse = ", "))
    message("Odds API did not return valid game data. ", api_msg)
    return(invisible(NULL))
  }

  if (nrow(api_data) == 0) {
    message("Odds API returned an empty dataset. No games are currently available.")
    return(invisible(NULL))
  }
  
  teams <- nflreadr::load_teams() |> 
    select(team_abbr, team_name)
  
  api_unnested <- api_data |> 
    unnest(bookmakers, names_repair = "unique") |>
    unnest(markets, names_repair = "unique") |>
    unnest(outcomes, names_repair = "unique") |> 
    janitor::clean_names() |> 
    rename(bookmaker_id = key_7, market = key_10, bookmaker = title, 
           last_update_api = last_update_9, last_update_markets = last_update_11) |> 
    filter(bookmaker_id %in% c("betmgm", "betrivers", "draftkings", "fanduel", 
                               "espnbet", "fanatics", "williamhill_us", "circasports")) |> 
    mutate(
      commence_time_parsed = ymd_hms(commence_time, tz = "UTC"),
      commence_time_est = with_tz(commence_time_parsed, tzone = "America/New_York"),
      game_date_est = as_date(commence_time_est),
      game_time_est = format(commence_time_est, "%I:%M %p"),
      commence_ny = as_date(commence_time_est)
    ) |>
    # Drop games as soon as kickoff arrives. This prevents sportsbook live
    # lines from being mixed into pregame spreads and totals calculations.
    filter(
      !is.na(commence_time_parsed),
      commence_time_parsed > pipeline_started_utc
    ) |>
    left_join(teams, by = c("home_team" = "team_name")) |> 
    rename(home_abbr = team_abbr) |> 
    left_join(teams, by = c("away_team" = "team_name")) |> 
    rename(away_abbr = team_abbr) |> 
    mutate(week = case_when(
      commence_ny < week_one_wednesday ~ 0,
      TRUE ~ as.numeric(floor((commence_ny - week_one_wednesday) / 7) + 1)
    )) |> 
    mutate(week = if_else(week == 23, 22, week)) |> 
    select(
      week,
      game_date_est,
      game_time_est,
      commence_ny,
      bookmaker_id,
      bookmaker,
      last_update_api,
      last_update_markets,
      market,
      home_team,
      home_abbr,
      away_team,
      away_abbr,
      name,
      price,
      point
    )
  
  if (nrow(api_unnested) == 0) {
    message(
      "Odds API returned no upcoming NFL games after the kickoff filter. ",
      "Existing output files will not be overwritten."
    )
    return(invisible(NULL))
  }

  return(api_unnested)
}


# Exact half-point lookup, interpolating only the unrounded model line.
margin <- read_csv("NFL_Odds/Data/nfl_margin_probs_2026.csv", show_col_types = FALSE)
stopifnot(!anyDuplicated(margin[c("market_line", "true_line")]))
prob_cols <- c("cover_probability", "push_probability", "loss_probability")
stopifnot(all(is.finite(as.matrix(margin[prob_cols]))))
interp <- function(market, final) {
  if (!is.finite(market) || !is.finite(final)) return(rep(NA_real_, 3))
  lo <- floor(final * 2) / 2
  f <- (final - lo) * 2
  a <- margin[margin$market_line == market & margin$true_line == lo, prob_cols]
  if (nrow(a) != 1) return(rep(NA_real_, 3))
  if (f == 0) return(as.numeric(unlist(a)))
  b <- margin[margin$market_line == market & margin$true_line == lo + 0.5, prob_cols]
  if (nrow(b) != 1) return(rep(NA_real_, 3))
  (1-f)*as.numeric(unlist(a)) + f*as.numeric(unlist(b))
}
# Regression checks from the pricing instructions.
p1 <- interp(3.5, .6*3.5+.4*(-.048))
p2 <- interp(3, .6*3+.4*(-.018))
stopifnot(abs(p1[1]-.5953)<.0001, abs(p2[1]-.5174)<.0001,
          abs(p2[2]-.0845)<.0001)
if ("--test" %in% commandArgs(trailingOnly=TRUE)) quit(status=0)
model_raw <- read_csv("Optimized NFL output.csv", show_col_types=FALSE) |>
  clean_names() |>
  transmute(week=as.numeric(week), team=clean_team_abbrs(team),
            opponent=clean_team_abbrs(opponent), model_line=as.numeric(model_line))
stopifnot(!anyDuplicated(model_raw[c("week","team","opponent")]))
model_raw <- filter(model_raw, is.finite(model_line))
api_data <- get_odds_api()
if (is.null(api_data)) stop("No upcoming odds returned; prior output preserved")
teams <- nflreadr::load_teams() |> select(team_abbr, team_logo_espn, team_name)
api_spreads <- api_data |>
  filter(market=="spreads", is.finite(point), is.finite(price), abs(price)>=100) |>
  left_join(teams, by=c("name"="team_name")) |>
  transmute(week, game=paste0(away_abbr,"@",home_abbr), game_date_est,
    game_time_est,last_update_api,last_update_markets,bookmaker_id,bookmaker,team=team_abbr,team_logo_espn,
    opponent=if_else(team_abbr==home_abbr,away_abbr,home_abbr),
    spread=point,spread_price=price) |>
  filter(!is.na(team), !is.na(opponent))
# Export Circa independently, preserving the original optimized blend,
# displayed sportsbook market quote, and best-book methodology.
circa_reference <- api_spreads |>
  filter(bookmaker_id == "circasports") |>
  group_by(week,game,team,game_date_est) |>
  summarise(circa_line=if (n_distinct(spread)==1L) first(spread) else NA_real_,
            circa_price=if (n_distinct(spread)==1L && n_distinct(spread_price)==1L)
              first(spread_price) else NA_real_,
            circa_last_update=if (n_distinct(spread)==1L && all(!is.na(last_update_markets)))
              max(last_update_markets) else NA_character_,.groups="drop")
odds <- api_spreads |>
  filter(bookmaker_id != "circasports") |>
  inner_join(model_raw, by=c("week","team","opponent")) |>
  mutate(median_spread_raw=median(spread), .by=c(week,game,team)) |>
  mutate(median_abs_spread_raw=median(abs(spread)), .by=c(week,game)) |>
  mutate(median_spread=sign(median_spread_raw)*round(median_abs_spread_raw*2)/2,
         true_spread=.6*median_spread+.4*model_line)
if (!nrow(odds)) stop("No exact week/team/opponent model matches; prior output preserved")
probs <- t(vapply(seq_len(nrow(odds)), function(i) interp(odds$spread[i],odds$true_spread[i]), numeric(3)))
odds$cover_probability <- probs[,1]
odds$push_probability <- probs[,2]
odds$loss_probability <- probs[,3]
odds <- odds |>
  mutate(implied=if_else(spread_price<0,abs(spread_price)/(abs(spread_price)+100),100/(spread_price+100)),
         edge=cover_probability-implied,
         distance=abs(spread-median_spread))
if (any(!is.finite(odds$edge))) warning("Some lines outside lookup coverage; excluded from pricing")
odds <- filter(odds,is.finite(edge))
if (!nrow(odds)) stop("No priceable spreads; prior output preserved")
# Main market quote is the actual available offering nearest consensus.
# Keep the two teams together only when both are priceable.
odds <- odds |> group_by(week,game) |> filter(n_distinct(team)==2) |> ungroup()
if (!nrow(odds)) stop("No complete matchups; prior output preserved")
summary <- odds |>
  group_by(week,game,team,team_logo_espn) |>
  arrange(distance,desc(edge),bookmaker,.by_group=TRUE) |>
  summarise(game_date_est=first(game_date_est),game_time_est=first(game_time_est),
     last_update_api=max(last_update_api),model_prediction=first(true_spread),
     market_line=first(spread),market_price=first(spread_price),
     cover_probability=first(cover_probability),edge=first(edge),
     best_book=bookmaker[which.max(edge)],best_line=spread[which.max(edge)],
     best_price=spread_price[which.max(edge)],best_cover_probability=cover_probability[which.max(edge)],
     best_edge=max(edge),.groups="drop") |>
  select(week,game,team,team_logo_espn,game_date_est,game_time_est,model_prediction,
         market_line,market_price,cover_probability,edge,best_book,best_line,best_price,
         best_cover_probability,best_edge,last_update_api)
summary <- summary |>
  left_join(circa_reference, by=c("week","game","team","game_date_est"))
write_csv(summary,"NFL_Odds/Data/spreads_odds.csv", na="")

package main

import (
    "context"
    "log"
    "net"
    pb "github.com/GoogleCloudPlatform/microservices-demo/src/frontend/genproto"
    "google.golang.org/grpc"
)

type dependencies struct {
    pb.UnimplementedCurrencyServiceServer
    pb.UnimplementedCartServiceServer
    pb.UnimplementedAdServiceServer
}

func (dependencies) GetSupportedCurrencies(context.Context, *pb.Empty) (*pb.GetSupportedCurrenciesResponse, error) {
    return &pb.GetSupportedCurrenciesResponse{CurrencyCodes: []string{"USD"}}, nil
}
func (dependencies) Convert(_ context.Context, req *pb.CurrencyConversionRequest) (*pb.Money, error) {
    return req.From, nil
}
func (dependencies) GetCart(context.Context, *pb.GetCartRequest) (*pb.Cart, error) {
    return &pb.Cart{}, nil
}
func (dependencies) GetAds(context.Context, *pb.AdRequest) (*pb.AdResponse, error) {
    return &pb.AdResponse{Ads: []*pb.Ad{{Text: "Acceptance fixture", RedirectUrl: "/"}}}, nil
}

func main() {
    listener, err := net.Listen("tcp", "127.0.0.1:7091")
    if err != nil { log.Fatal(err) }
    server := grpc.NewServer()
    deps := dependencies{}
    pb.RegisterCurrencyServiceServer(server, deps)
    pb.RegisterCartServiceServer(server, deps)
    pb.RegisterAdServiceServer(server, deps)
    log.Fatal(server.Serve(listener))
}

